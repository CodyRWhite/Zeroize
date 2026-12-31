"""The single choke point for running external commands.

Every ``nvme``, ``hdparm``, ``lsblk``, ``sg_sanitize`` and ``dmidecode`` call in
the application goes through :func:`run`. Centralising it buys three things
that matter for a tool that destroys data:

* **An audit trail.** The full argument vector is logged *before* the command
  runs, and the exit status and stderr are logged after. A disputed erase can
  be reconstructed from the log without trusting the certificate.
* **One place that holds things back.** Under :func:`set_dry_run` only commands
  on a list of known reads are started; under :func:`set_simulation` only those
  that never open a drive. Everything else is logged and skipped. What touches
  hardware without a command - a write below ``/sys``, a device opened for
  writing - goes through :func:`write_sysfs` or :func:`refuse_in_rehearsal`.
* **Consistent failure handling.** Callers get a :class:`CommandResult` and
  decide; only :func:`run_checked` raises. Discovery code in particular must
  tolerate a missing or unhappy tool rather than aborting the whole scan.

Commands are always passed as a list and never through a shell, so a device
path or serial number containing shell metacharacters cannot be re-interpreted.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .logging_setup import get_logger

_log = get_logger("Process")

_dry_run = False
_simulation = False

#: One device node, or one word such as a unit name or a DMI keyword. Neither
#: can start with a dash, so an option can never pass as an argument.
_NODE = r"/dev/[\w./:+-]+"
_WORD = r"\w[\w.@:-]*"

#: What may still run under ``--dry-run``, as the exact forms the code uses.
#: One regular expression per argument, and the whole command has to match.
#:
#: This is a list of what is allowed, never of what is forbidden. It used to
#: name hdparm's dangerous options, missed ``--sanitize-block-erase``, and a dry
#: run destroyed the drive. A form that is missing here costs a line in a log;
#: a form missing from a list of forbidden ones costs somebody's data.
#:
#: These describe the machine and never open a drive, so a simulation may use
#: them too - the certificate volume is found with ``lsblk``.
_MACHINE_QUERIES: tuple[tuple[str, ...], ...] = (
    ("lsblk", "--json", "--bytes", "--paths"),
    ("lsblk", "--json", "--bytes", "--paths", "--output-all"),
    ("lsblk", "--json", "--bytes", "--paths", "--output", r"[A-Z0-9,:-]+"),
    ("lsblk", "--json", "--paths", "--output", r"[A-Z0-9,:-]+"),
    ("lsblk", "-O"),
    ("lsblk", "-o", r"[A-Z0-9,:-]+"),
    ("findmnt", "-A"),
    ("dmidecode", "-s", _WORD),
    ("uname", "-a"),
    ("free", "-h"),
    ("lsusb",),
    ("lspci", "-nn"),
    ("dmesg", "--ctime"),
    ("cat", "/proc/partitions"),
    ("cat", "/proc/cmdline"),
    ("systemctl", "--failed", "--no-pager"),
    ("journalctl", "-b", "--no-pager"),
    ("journalctl", "-u", _WORD, "--no-pager"),
    ("udevadm", "settle"),
)

#: These ask a drive about itself. Fine in a dry run, which is about real
#: drives; held back in a simulation, where the path belongs to an invented
#: drive and may be the name of a real one.
_DRIVE_QUERIES: tuple[tuple[str, ...], ...] = (
    ("blkid",),
    ("hdparm", "-I", _NODE),
    ("hdparm", "--sanitize-status", _NODE),
    ("smartctl", "-a", _NODE),
    ("nvme", "list", "-o", "json"),
    ("nvme", "list", "--output-format=json"),
    ("nvme", "id-ctrl|id-ns|list-ns|smart-log|sanitize-log", _NODE),
    ("nvme", "id-ctrl|id-ns|list-ns|smart-log|sanitize-log", _NODE, "-o", "json"),
    ("nvme", "id-ctrl|id-ns|list-ns|smart-log|sanitize-log", _NODE, "--output-format=json"),
    ("nvme", "sanitize-log", _NODE, "--rae", "-o", "json"),
    ("nvme", "sanitize-log", _NODE, "--rae", "--output-format=json"),
    ("nvme", "sanitize-log", _NODE, "-H"),
    ("nvme", "sanitize-log", _NODE, "-H", "--rae"),
)


class HardwareChangeRefused(RuntimeError):
    """A dry run or a simulation reached code that would change hardware.

    Deliberately not an :class:`OSError`: callers tolerate those as a drive
    being awkward, and this is a mistake in the caller that must not be
    mistaken for one.
    """


class CommandError(RuntimeError):
    """Raised by :func:`run_checked` when a command fails or is missing."""

    def __init__(self, result: CommandResult) -> None:
        self.result = result
        super().__init__(result.failure_summary)


@dataclass(slots=True)
class CommandResult:
    """Outcome of one external command."""

    argv: list[str]
    returncode: int
    stdout: str
    stderr: str
    duration_seconds: float
    timed_out: bool = False
    not_found: bool = False
    #: True when a dry run or a simulation held the command back. ``ok`` is true
    #: as well, so a caller that reads the output as an answer checks this first.
    skipped: bool = False

    @property
    def ok(self) -> bool:
        return self.returncode == 0 and not self.timed_out and not self.not_found

    @property
    def display(self) -> str:
        """The command as a copy-pasteable string, for logs and certificates."""
        return " ".join(self.argv)

    @property
    def failure_summary(self) -> str:
        """One line explaining what went wrong, suitable for the UI."""
        if self.not_found:
            return f"{self.argv[0]} is not installed"
        if self.timed_out:
            return f"{self.display} timed out after {self.duration_seconds:.0f}s"
        detail = (self.stderr or self.stdout or "").strip().splitlines()
        first_line = detail[0] if detail else "no output"
        return f"{self.display} exited {self.returncode}: {first_line}"


def set_dry_run(enabled: bool) -> None:
    """Turn the global dry-run guard on or off.

    Under dry run, commands known to be read-only still execute so the UI shows
    real hardware. Everything else is logged and skipped.
    """
    global _dry_run
    _dry_run = enabled
    _log.info("Dry-run mode %s", "enabled" if enabled else "disabled")


def is_dry_run() -> bool:
    return _dry_run


def set_simulation(enabled: bool) -> None:
    """Turn the global simulation guard on or off.

    The invented drives are called ``/dev/sda`` and ``/dev/nvme0n1``, and so are
    real ones. Under simulation nothing that opens a drive is started at all,
    not even to read from it.
    """
    global _simulation
    _simulation = enabled
    _log.info("Simulation mode %s", "enabled" if enabled else "disabled")


def is_simulation() -> bool:
    return _simulation


def rehearsal_mode() -> str:
    """``"simulation"``, ``"dry run"``, or an empty string when this is real."""
    if _simulation:
        return "simulation"
    return "dry run" if _dry_run else ""


def refuse_in_rehearsal(action: str) -> None:
    """Raise :class:`HardwareChangeRefused` in a dry run or a simulation.

    Call this directly beside whatever touches the hardware, not in the code
    that leads there, so that no caller can forget it.
    """
    mode = rehearsal_mode()
    if mode:
        _log.error("Refused in a %s: %s", mode, action)
        raise HardwareChangeRefused(f"refused in a {mode}: {action}")


def write_sysfs(path: Path, text: str) -> None:
    """Write *text* to a kernel control file. The only way this code does so.

    A write below ``/sys`` detaches drives and changes how the machine sleeps,
    without any command that :func:`run` could hold back.
    """
    refuse_in_rehearsal(f"write {text.strip()!r} to {path}")
    _log.info("Writing %r to %s", text.strip(), path)
    path.write_text(text, encoding="ascii")


def tool_available(name: str) -> bool:
    """True when *name* is on ``PATH``."""
    return shutil.which(name) is not None


def _matches(argv: list[str], forms: tuple[tuple[str, ...], ...]) -> bool:
    """True when *argv* is, argument for argument, one of *forms*."""
    return any(
        len(form) == len(argv)
        and all(re.fullmatch(part, argument) for part, argument in zip(form, argv, strict=True))
        for form in forms
    )


def _is_held_back(argv: list[str]) -> bool:
    """True when the current mode must not start *argv*.

    Anything unknown is held back.
    """
    if _matches(argv, _MACHINE_QUERIES):
        return False
    if _simulation:
        return True
    return _dry_run and not _matches(argv, _DRIVE_QUERIES)


def run(
    argv: list[str],
    *,
    timeout: float | None = 120.0,
    input_text: str | None = None,
    check: bool = False,
    log_output: bool = True,
) -> CommandResult:
    """Run *argv* and return a :class:`CommandResult`.

    Never raises for a non-zero exit unless *check* is set; a missing binary and
    a timeout are likewise reported in the result rather than thrown, so
    discovery can degrade gracefully when an optional tool is absent.
    """
    if _is_held_back(argv):
        _log.warning("%s - not executed: %s", rehearsal_mode().upper(), " ".join(argv))
        return CommandResult(
            argv=list(argv),
            returncode=0,
            stdout="",
            stderr="",
            duration_seconds=0.0,
            skipped=True,
        )

    _log.info("Executing: %s", " ".join(argv))
    started = time.monotonic()
    try:
        completed = subprocess.run(  # noqa: S603 - argv list, never shell=True
            argv,
            capture_output=True,
            text=True,
            timeout=timeout,
            input=input_text,
            # Without this a child with nothing to read inherits OUR stdin.
            # nvme-cli asks "Type 'YES' to proceed:" before a destructive
            # command, and hdparm has prompts of its own. Inheriting a stdin
            # nobody is driving means the prompt blocks until the timeout -
            # six hours for a format - while the heartbeat reports the erase
            # as "in progress". A closed stdin turns that silent hang into an
            # immediate, readable failure.
            stdin=None if input_text is not None else subprocess.DEVNULL,
            check=False,
        )
    except FileNotFoundError:
        elapsed = time.monotonic() - started
        _log.error("Command not found: %s", argv[0])
        result = CommandResult(
            argv=list(argv),
            returncode=127,
            stdout="",
            stderr=f"{argv[0]}: not found",
            duration_seconds=elapsed,
            not_found=True,
        )
    except subprocess.TimeoutExpired as expired:
        elapsed = time.monotonic() - started
        _log.error("Command timed out after %.0fs: %s", elapsed, " ".join(argv))
        result = CommandResult(
            argv=list(argv),
            returncode=124,
            stdout=_as_text(expired.stdout),
            stderr=_as_text(expired.stderr),
            duration_seconds=elapsed,
            timed_out=True,
        )
    else:
        elapsed = time.monotonic() - started
        result = CommandResult(
            argv=list(argv),
            returncode=completed.returncode,
            stdout=completed.stdout or "",
            stderr=completed.stderr or "",
            duration_seconds=elapsed,
        )
        if result.ok:
            _log.debug("Completed in %.2fs: %s", elapsed, " ".join(argv))
        else:
            _log.warning("Exit %d after %.2fs: %s", result.returncode, elapsed, " ".join(argv))

    if log_output:
        _log_streams(result)
    if check and not result.ok:
        raise CommandError(result)
    return result


def run_checked(argv: list[str], **kwargs) -> CommandResult:
    """:func:`run` that raises :class:`CommandError` unless the command succeeds."""
    return run(argv, check=True, **kwargs)


def run_with_heartbeat(
    argv: list[str],
    *,
    heartbeat: Callable[[float], bool],
    interval: float = 1.0,
    timeout: float | None = None,
    input_text: str | None = None,
) -> CommandResult:
    """Run *argv* while calling *heartbeat* roughly every *interval* seconds.

    Several erase commands block for minutes or hours with no output at all -
    ``nvme format`` and ``hdparm --security-erase`` both do. Without this the
    interface would freeze on an indeterminate spinner and the operator would
    have no way to tell a working erase from a hung one.

    *heartbeat* receives the elapsed seconds and returns ``True`` to keep
    waiting or ``False`` to abandon the wait. Abandoning does **not** kill the
    command: a half-completed firmware erase is worse than a completed one, and
    several of these commands cannot be interrupted safely at all. The caller
    gets a result flagged ``timed_out`` while the command finishes in its own
    thread, which is the honest representation of what is happening.
    """
    import threading

    outcome: dict[str, CommandResult] = {}

    def worker() -> None:
        outcome["result"] = run(argv, timeout=timeout, input_text=input_text)

    thread = threading.Thread(target=worker, name=f"cmd-{argv[0]}", daemon=True)
    started = time.monotonic()
    thread.start()

    while thread.is_alive():
        thread.join(interval)
        elapsed = time.monotonic() - started
        if not thread.is_alive():
            break
        if not heartbeat(elapsed):
            _log.warning(
                "Stopped waiting for %s after %.0fs; the command is still running "
                "and will not be interrupted",
                " ".join(argv),
                elapsed,
            )
            return CommandResult(
                argv=list(argv),
                returncode=124,
                stdout="",
                stderr="wait abandoned by caller; command still running",
                duration_seconds=elapsed,
                timed_out=True,
            )

    return outcome.get(
        "result",
        CommandResult(
            argv=list(argv),
            returncode=1,
            stdout="",
            stderr="command thread produced no result",
            duration_seconds=time.monotonic() - started,
        ),
    )


def _as_text(stream: str | bytes | None) -> str:
    if stream is None:
        return ""
    if isinstance(stream, bytes):
        return stream.decode("utf-8", errors="replace")
    return stream


def _log_streams(result: CommandResult) -> None:
    """Log stdout at debug and stderr at warning, both truncated for sanity."""
    for name, text, level in (
        ("stdout", result.stdout, "debug"),
        ("stderr", result.stderr, "warning"),
    ):
        trimmed = (text or "").strip()
        if not trimmed:
            continue
        if len(trimmed) > 4000:
            trimmed = trimmed[:4000] + " ... [truncated]"
        getattr(_log, level)("%s %s: %s", result.argv[0], name, trimmed)
