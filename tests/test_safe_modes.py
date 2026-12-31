"""``--dry-run`` and ``--simulate`` must never change anything.

Both modes are a promise that a drive is safe, and both have broken it: a dry
run let ``hdparm --sanitize-block-erase`` through, and a simulation detached the
real drive that shared a name with an invented one. Neither showed in the
interface, because the mode banner said the opposite.

No test here touches hardware. Every way out of the process is replaced by a
recorder - external commands, writes below ``/sys``, and opens below ``/dev`` -
and the tests assert on what was recorded.
"""

from __future__ import annotations

import ast
import dataclasses
import errno
import glob
import importlib
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from unittest.mock import MagicMock

import pytest

import zeroize
from zeroize import cli, diagnostics, discovery, process
from zeroize.config import Settings
from zeroize.discovery import ata, nvme
from zeroize.discovery.block_devices import _LSBLK_COLUMNS
from zeroize.discovery.simulation import simulated_devices
from zeroize.erase import engine, unfreeze
from zeroize.erase.methods import ALL_METHODS, METHODS_BY_KEY
from zeroize.models import AtaSecurity, Device, DeviceKind, NvmeCapabilities

_PACKAGE = Path(zeroize.__file__).parent

# --------------------------------------------------------------------------
# What each command does, written down independently of the code under test
# --------------------------------------------------------------------------

#: Commands that only read. Anything not matched here or in _CHANGES fails the
#: tests, so a new command has to be classified by a person.
_READS = (
    r"lsblk( .*)?",
    r"blkid",
    r"findmnt -A",
    r"dmidecode -s \S+",
    r"uname -a",
    r"free -h",
    r"lsusb",
    r"lspci -nn",
    r"dmesg --ctime",
    r"cat /proc/(partitions|cmdline)",
    r"systemctl --failed --no-pager",
    r"journalctl (-b|-u \S+) --no-pager",
    r"udevadm settle",
    r"smartctl -a \S+",
    r"hdparm (-I|--sanitize-status) \S+",
    r"nvme (list|(id-ctrl|id-ns|list-ns|smart-log|sanitize-log) \S+)( -H)?( --rae)?( -o json| --output-format=json)?",
)

#: Commands that change a drive, the kernel's view of it, or the machine, plus
#: the two capability probes that are held back because they are erase commands.
_CHANGES = (
    r"hdparm .*--security-.*",
    r"hdparm .*--sanitize-(block-erase|crypto-scramble) .*",
    r"nvme (format|sanitize|ns-rescan) .*",
    r"sg_sanitize .*",
    r"blkdiscard .*",
    r"partx -d .*",
    r"blockdev --rereadpt .*",
    r"udevadm trigger .*",
    r"blkid -g",
    r"umount .*",
    r"rtcwake .*",
)

#: Programs that would open a drive, and so must not run in a simulation.
_DRIVE_PROGRAMS = {"hdparm", "nvme", "smartctl", "sg_sanitize", "blkid", "blkdiscard"}


def _matches(patterns, argv) -> bool:
    line = " ".join(argv)
    return any(re.fullmatch(pattern, line) for pattern in patterns)


def _changes_something(argv) -> bool:
    reads, changes = _matches(_READS, argv), _matches(_CHANGES, argv)
    assert reads != changes, f"classify this command in the test tables: {argv}"
    return changes


# --------------------------------------------------------------------------
# The fake machine
# --------------------------------------------------------------------------

@dataclasses.dataclass
class FakeMachine:
    """Records everything that would have reached the real one."""

    commands: list[list[str]] = dataclasses.field(default_factory=list)
    sysfs_writes: list[tuple[str, str]] = dataclasses.field(default_factory=list)
    device_opens: list[tuple[str, int]] = dataclasses.field(default_factory=list)
    #: Set to make nvme-cli reject --force, which builds the retry command.
    old_nvme_cli: bool = False

    @property
    def changing_commands(self) -> list[list[str]]:
        return [argv for argv in self.commands if _changes_something(argv)]

    def assert_untouched(self) -> None:
        """Nothing changed. Reads are allowed."""
        assert self.changing_commands == []
        assert self.sysfs_writes == []
        assert [path for path, flags in self.device_opens if flags & os.O_ACCMODE] == []

    def assert_no_drive_contact(self) -> None:
        """Nothing changed, and no drive was even asked a question."""
        self.assert_untouched()
        assert [argv for argv in self.commands if argv[0] in _DRIVE_PROGRAMS] == []
        assert self.device_opens == []

    def answer(self, argv: list[str]) -> tuple[int, str, str]:
        line = " ".join(argv)
        if line.startswith("hdparm -I"):
            return 0, "Security: \n\tMaster password\n\t\tsupported\n\tnot\tenabled\n\tnot\tfrozen\n", ""
        if line.startswith("hdparm --sanitize-status"):
            return 0, "SD0 Sanitize Idle\n", ""
        if self.old_nvme_cli and "--force" in argv:
            return 1, "", "unrecognized option '--force'"
        # Refused, so that the caller stops here instead of polling for a
        # result this machine will never produce.
        if "--sanitize-" in line or line.startswith("nvme sanitize "):
            return 1, "", "refused by the fake machine"
        return 0, "", ""


@pytest.fixture
def machine(monkeypatch):
    fake = FakeMachine()

    def fake_run(argv, **_kwargs):
        fake.commands.append(list(argv))
        returncode, stdout, stderr = fake.answer(list(argv))
        return subprocess.CompletedProcess(argv, returncode, stdout, stderr)

    def no_popen(*arguments, **_kwargs):
        raise AssertionError(f"a program was started past the recorder: {arguments}")

    real_write_text, real_read_text, real_exists = Path.write_text, Path.read_text, Path.exists
    real_open = os.open

    def write_text(self, data, *arguments, **kwargs):
        if str(self).startswith("/sys/"):
            fake.sysfs_writes.append((str(self), data))
            return len(data)
        return real_write_text(self, data, *arguments, **kwargs)

    def read_text(self, *arguments, **kwargs):
        if str(self) == "/sys/power/mem_sleep":
            return "[s2idle] deep\n"
        return real_read_text(self, *arguments, **kwargs)

    def exists(self, *arguments, **kwargs):
        if re.fullmatch(r"/sys/(block/\w+/device/delete|power/mem_sleep)", str(self)):
            return True
        return real_exists(self, *arguments, **kwargs)

    def open_descriptor(path, flags, *arguments, **kwargs):
        if str(path).startswith("/dev/"):
            fake.device_opens.append((str(path), flags))
            raise OSError(errno.ENXIO, "the fake machine has no drives")
        return real_open(path, flags, *arguments, **kwargs)

    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.setattr(subprocess, "Popen", no_popen)
    monkeypatch.setattr(Path, "write_text", write_text)
    monkeypatch.setattr(Path, "read_text", read_text)
    monkeypatch.setattr(Path, "exists", exists)
    monkeypatch.setattr(os, "open", open_descriptor)
    monkeypatch.setattr(glob, "glob", lambda _pattern: ["/sys/class/scsi_host/host0/scan"])
    monkeypatch.setattr(shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(time, "sleep", lambda _seconds: None)

    # The identity check reads the real sysfs, where these drives don't exist.
    monkeypatch.setattr(engine, "confirm_identity", lambda _device: "")
    monkeypatch.setattr(cli, "setup_logging", lambda **_kwargs: Path("/dev/null"))
    monkeypatch.setattr(cli, "load_settings", Settings)
    monkeypatch.setattr(cli, "_require_root", lambda _action: True)

    yield fake
    _leave_modes()


def _leave_modes() -> None:
    process.set_dry_run(False)
    process.set_simulation(False)


def _real(device: Device, **changes) -> Device:
    """A copy of an invented drive that the code takes for a real one."""
    return dataclasses.replace(device, simulated=False, **changes)


def _frozen_sata() -> Device:
    return next(device for device in simulated_devices() if device.ata and device.ata.frozen)


def _drive_for(method) -> Device:
    """A real-looking drive that supports *method*."""
    device = Device(
        path="/dev/sdx",
        name="sdx",
        kind=DeviceKind.ATA,
        model="Test drive",
        serial="TEST-SERIAL",
        size_bytes=1_000_000_000,
    )
    if method.key.startswith("nvme"):
        device.path, device.name, device.kind = "/dev/nvme9n1", "nvme9n1", DeviceKind.NVME
        device.nvme = NvmeCapabilities(
            controller_path="/dev/nvme9",
            namespace_id=1,
            format_supported=True,
            crypto_erase_supported=True,
            sanitize_crypto_supported=True,
            sanitize_block_supported=True,
            sanitize_overwrite_supported=True,
        )
    else:
        device.ata = AtaSecurity(
            supported=True,
            enhanced_erase_supported=True,
            ata_sanitize_crypto_supported=True,
            ata_sanitize_block_supported=True,
            scsi_sanitize_supported=True,
        )
    return device


def _erase(device: Device, method, monkeypatch):
    """Run one erase through the whole engine, past the capability gate."""
    verdict = type("Verdict", (), {"method": method, "supported": True, "reason": ""})()
    monkeypatch.setattr(engine, "availability_for", lambda _device: [verdict])
    return engine.erase_devices([(device, method)], Settings())


# --------------------------------------------------------------------------
# Dry run: commands
# --------------------------------------------------------------------------

@pytest.mark.parametrize("flag", ["--sanitize-block-erase", "--sanitize-crypto-scramble"])
def test_dry_run_holds_back_an_ata_sanitize(machine, flag):
    """The bug that destroyed drives: these counted as reading."""
    process.set_dry_run(True)

    result = process.run(["hdparm", "--yes-i-know-what-i-am-doing", flag, "/dev/sdx"])

    assert result.skipped
    assert machine.commands == []


@pytest.mark.parametrize("method", ALL_METHODS, ids=lambda method: method.key)
def test_no_erase_method_changes_anything_in_a_dry_run(machine, monkeypatch, method):
    process.set_dry_run(True)

    summary = _erase(_drive_for(method), method, monkeypatch)

    machine.assert_untouched()
    assert summary.results[0].succeeded, summary.results[0].error_messages


def _every_command_the_erase_code_builds(machine, monkeypatch) -> list[list[str]]:
    """Run every method for real against the fake machine and keep the argvs."""
    for old_nvme_cli in (False, True):
        machine.old_nvme_cli = old_nvme_cli
        for method in ALL_METHODS:
            _erase(_drive_for(method), method, monkeypatch)

    frozen = _real(_frozen_sata())
    unfreeze.unfreeze(frozen)
    unfreeze.unfreeze(frozen, allow_suspend=True)
    discovery.refresh_stale_caches([_drive_for(METHODS_BY_KEY["ata-secure-erase"])])
    ata.read_scsi_sanitize_support("/dev/sdx")
    nvme.probe_sanitize_reachable("/dev/nvme9")

    recorded = [list(argv) for argv in dict.fromkeys(map(tuple, machine.commands))]
    machine.commands.clear()
    machine.sysfs_writes.clear()
    machine.device_opens.clear()
    return recorded


def test_dry_run_holds_back_every_changing_command_the_code_can_build(machine, monkeypatch):
    commands = _every_command_the_erase_code_builds(machine, monkeypatch)
    changing = [argv for argv in commands if _changes_something(argv)]

    # The collection itself must not quietly shrink to nothing.
    for expected in (
        "--security-set-pass", "--security-erase", "--security-erase-enhanced",
        "--sanitize-block-erase", "--sanitize-crypto-scramble", "--sanact=1", "--sanact=2",
        "--sanact=3", "--sanact=4", "--ses=1", "--ses=2", "--crypto", "--block", "blkdiscard",
        "rtcwake", "partx", "blockdev", "trigger", "ns-rescan",
    ):  # fmt: skip
        assert any(expected in argv for argv in changing), f"{expected} was never built"
    assert any(argv[:2] == ["nvme", "format"] and "--force" not in argv for argv in changing)

    process.set_dry_run(True)
    for argv in changing:
        assert process.run(argv).skipped, argv
        assert process.run_with_heartbeat(argv, heartbeat=lambda _elapsed: True).skipped, argv
    assert machine.commands == []


def test_every_command_in_the_source_is_one_the_tests_know(machine):
    """A program added to the code has to be added to the tables above."""
    known = {re.match(r"[a-z_]+", pattern)[0] for pattern in _READS + _CHANGES}
    found: set[str] = set()
    for source in _PACKAGE.rglob("*.py"):
        if source.name == "main_window.py":
            continue  # opens the finished certificate in a viewer; no drive involved
        for node in ast.walk(ast.parse(source.read_text(encoding="utf-8"))):
            literals = []
            if isinstance(node, ast.Call):
                name = getattr(node.func, "id", getattr(node.func, "attr", ""))
                if name in ("run", "run_checked", "run_with_heartbeat", "_capture"):
                    literals = node.args
            elif isinstance(node, ast.Assign) and any(
                "argv" in getattr(target, "id", "") for target in node.targets
            ):
                literals = [node.value]
            for literal in literals:
                if isinstance(literal, ast.List) and literal.elts:
                    first = literal.elts[0]
                    if isinstance(first, ast.Constant):
                        found.add(first.value)
    found |= {argv[0] for _name, argv in diagnostics._SYSTEM_COMMANDS}

    assert {"hdparm", "nvme", "blkdiscard", "rtcwake", "umount", "partx"} <= found
    assert found <= known


@pytest.mark.parametrize(
    "command",
    [
        "hdparm /dev/sdx",
        "hdparm -I /dev/sdx --sanitize-block-erase",
        "hdparm --yes-i-know-what-i-am-doing --sanitize-overwrite hex:0 /dev/sdx",
        "hdparm --security-disable Zeroize /dev/sdx",
        "hdparm --trim-sector-ranges 0:8 /dev/sdx",
        "hdparm --write-sector 0 /dev/sdx",
        "hdparm -y /dev/sdx",
        "nvme",
        "nvme write /dev/nvme9n1",
        "nvme id-ctrl /dev/nvme9 --raw-write",
        "nvme delete-ns /dev/nvme9",
        "smartctl -t long /dev/sdx",
        "smartctl -s off /dev/sdx",
        "sg_format --format /dev/sdx",
        "sg_sanitize --dry-run --block /dev/sdx",
        "dd if=/dev/zero of=/dev/sdx",
        "wipefs -a /dev/sdx",
        "sgdisk --zap-all /dev/sdx",
        "partprobe /dev/sdx",
        "shred /dev/sdx",
        "tee /sys/block/sdx/device/delete",
        "blkid -g",
        "udevadm trigger",
        "dmesg -C",
        "dmidecode --dump-bin /dev/sdx",
        "journalctl --vacuum-size=1",
        "cat /dev/sdx",
        "sh -c true",
        "/opt/lsblk",
        "something-new",
    ],
)
def test_dry_run_holds_back_what_it_does_not_know(machine, command):
    process.set_dry_run(True)

    assert process.run(command.split()).skipped
    assert machine.commands == []


def test_dry_run_still_reads(machine):
    """A dry run that could not enumerate drives would rehearse nothing."""
    process.set_dry_run(True)
    reads = [
        ["lsblk", "--json", "--bytes", "--paths"],
        ["lsblk", "--json", "--bytes", "--paths", "--output", ",".join(_LSBLK_COLUMNS)],
        ["hdparm", "-I", "/dev/sdx"],
        ["hdparm", "--sanitize-status", "/dev/sdx"],
        ["nvme", "list", "-o", "json"],
        ["nvme", "id-ctrl", "/dev/nvme9", "-o", "json"],
        ["nvme", "sanitize-log", "/dev/nvme9", "--rae", "--output-format=json"],
        ["nvme", "sanitize-log", "/dev/nvme9", "-H", "--rae"],
        ["smartctl", "-a", "/dev/sdx"],
        ["dmidecode", "-s", "system-serial-number"],
        ["journalctl", "-u", "zeroize-prepare-session.service", "--no-pager"],
        *(argv for _name, argv in diagnostics._SYSTEM_COMMANDS),
    ]

    for argv in reads:
        assert not process.run(argv).skipped, argv
    assert machine.commands == reads


def test_a_held_back_probe_is_not_an_answer(machine):
    """No answer must not read as "the drive accepts this"."""
    process.set_dry_run(True)

    assert nvme.probe_sanitize_reachable("/dev/nvme9") is None
    assert ata.read_scsi_sanitize_support("/dev/sdx") is False


def test_dry_run_does_not_verify_a_drive_nothing_was_erased_on(machine, monkeypatch):
    process.set_dry_run(True)
    method = METHODS_BY_KEY["ata-secure-erase"]

    summary = _erase(_drive_for(method), method, monkeypatch)

    assert summary.results[0].verification_passed is None
    assert machine.device_opens == []


# --------------------------------------------------------------------------
# Unfreezing: /sys and suspend
# --------------------------------------------------------------------------

def test_the_fake_machine_sees_a_real_unfreeze(machine):
    """Without this, the tests below could pass because nothing is recorded."""
    unfreeze.unfreeze(_real(_frozen_sata()))
    unfreeze.unfreeze(_real(_frozen_sata()), allow_suspend=True)

    assert ("/sys/block/sda/device/delete", "1\n") in machine.sysfs_writes
    assert ("/sys/class/scsi_host/host0/scan", "- - -\n") in machine.sysfs_writes
    assert ("/sys/power/mem_sleep", "deep\n") in machine.sysfs_writes
    assert ["rtcwake", "-m", "mem", "-s", "3"] in machine.commands


@pytest.mark.parametrize("extra", [[], ["--suspend"]])
def test_simulated_unfreeze_command_reaches_nothing(machine, capsys, extra):
    """The invented /dev/sda shares its name with a real drive."""
    status = cli.main(["--simulate", "unfreeze", "--device", "/dev/sda", *extra])

    machine.assert_no_drive_contact()
    assert status == 0
    output = capsys.readouterr().out
    assert "nothing was detached" in output
    assert "simulation" in output.lower()


@pytest.mark.parametrize("extra", [[], ["--suspend"]])
def test_dry_run_unfreeze_command_changes_nothing(machine, monkeypatch, capsys, extra):
    monkeypatch.setattr(discovery, "discover_devices", lambda **_kwargs: [_real(_frozen_sata())])

    status = cli.main(["--dry-run", "unfreeze", "--device", "/dev/sda", *extra])

    machine.assert_untouched()
    assert status == 0
    assert "nothing was detached" in capsys.readouterr().out


@pytest.mark.parametrize("allow_suspend", [False, True])
@pytest.mark.parametrize("nvme_blocked", [False, True])
def test_a_simulated_drive_is_never_unfrozen_even_without_the_switch(
    machine, allow_suspend, nvme_blocked
):
    """The drive says it is invented; that has to be enough on its own."""
    device = _frozen_sata()
    if nvme_blocked:
        device = next(item for item in simulated_devices() if item.name == "nvme1n1")
        device.nvme.sanitize_reachable = False

    cleared, detail = unfreeze.unfreeze(device, allow_suspend=allow_suspend)

    machine.assert_no_drive_contact()
    assert cleared is False
    assert "nothing was detached" in detail


def test_the_automatic_unfreeze_is_off_in_a_dry_run(machine):
    """It runs before the drive list is drawn, so nobody would have asked."""
    process.set_dry_run(True)

    assert unfreeze.clear_freezes([_real(_frozen_sata())]) == []
    machine.assert_untouched()


def test_the_automatic_unfreeze_ignores_simulated_drives(machine):
    assert unfreeze.clear_freezes([_frozen_sata()]) == []
    machine.assert_no_drive_contact()


@pytest.mark.parametrize("switch", ["set_dry_run", "set_simulation"])
def test_the_lowest_level_refuses_in_both_modes(machine, switch):
    """Not only the callers: the functions that touch hardware refuse too."""
    getattr(process, switch)(True)
    from zeroize.erase import overwrite

    for name in ("delete", "scan"):
        with pytest.raises(process.HardwareChangeRefused):
            process.write_sysfs(Path("/sys/block/sdx/device") / name, "1\n")
    with pytest.raises(process.HardwareChangeRefused):
        overwrite._open_device("/dev/sdx")
    assert unfreeze.suspend_to_ram()[0] is False
    assert unfreeze.detach_and_rescan(_real(_frozen_sata()))[0] is False

    assert machine.commands == []
    assert machine.sysfs_writes == []
    assert machine.device_opens == []


def test_nothing_writes_to_sysfs_or_a_device_past_the_guard():
    """write_sysfs and _open_device are the only two ways to change hardware.

    A write added anywhere else would not know about either mode.
    """
    writers: set[tuple[str, str]] = set()
    for source in _PACKAGE.rglob("*.py"):
        tree = ast.parse(source.read_text(encoding="utf-8"))
        for function in ast.walk(tree):
            if not isinstance(function, ast.FunctionDef):
                continue
            for node in ast.walk(function):
                name = getattr(node, "attr", "")
                if name in ("write_text", "write_bytes", "O_WRONLY", "O_RDWR", "ioctl", "Popen"):
                    writers.add((source.relative_to(_PACKAGE).as_posix(), function.name))

    assert writers == {
        ("process.py", "write_sysfs"),
        ("erase/overwrite.py", "_open_device"),
        # Files the operator asked for: configuration, certificate, diagnostics.
        ("config.py", "write_example_config"),
        ("certificate/pdf.py", "write_json_sidecar"),
        ("diagnostics.py", "_capture"),
        ("diagnostics.py", "collect_diagnostics"),
        ("diagnostics.py", "_capture_drive_detail"),
    }


# --------------------------------------------------------------------------
# Simulation: everything else that could reach a real drive
# --------------------------------------------------------------------------

@pytest.mark.parametrize("method", ALL_METHODS, ids=lambda method: method.key)
def test_a_simulated_erase_reaches_no_drive(machine, monkeypatch, method):
    device = dataclasses.replace(_drive_for(method), simulated=True)

    summary = _erase(device, method, monkeypatch)

    machine.assert_no_drive_contact()
    assert summary.results[0].succeeded, summary.results[0].error_messages


def test_a_simulated_erase_does_not_look_for_the_drive(machine, monkeypatch):
    """An invented serial is on no real drive, so the check can only refuse."""

    def refuse(_device):
        raise AssertionError("looked up an invented drive in the real sysfs")

    method = METHODS_BY_KEY["overwrite-zero"]
    device = dataclasses.replace(_drive_for(method), simulated=True)
    monkeypatch.setattr(engine, "confirm_identity", refuse)

    assert _erase(device, method, monkeypatch).results[0].succeeded


def test_a_mounted_simulated_drive_unmounts_nothing(machine, monkeypatch):
    method = METHODS_BY_KEY["ata-secure-erase"]
    device = dataclasses.replace(_drive_for(method), simulated=True, mountpoints=["/mnt"])
    settings = Settings()
    settings.safety.allow_mounted_devices = True
    verdict = type("Verdict", (), {"method": method, "supported": True, "reason": ""})()
    monkeypatch.setattr(engine, "availability_for", lambda _device: [verdict])

    engine.erase_devices([(device, method)], settings)

    machine.assert_no_drive_contact()


def test_simulated_diagnostics_ask_no_drive(machine, tmp_path):
    cli.main(["--simulate", "diagnostics", "--output", str(tmp_path / "out")])

    machine.assert_no_drive_contact()
    note = (tmp_path / "out" / "drives" / "sda.txt").read_text(encoding="utf-8")
    assert "not run" in note


def test_diagnostics_for_simulated_drives_need_no_switch(machine, tmp_path):
    diagnostics._capture_drive_detail(tmp_path, simulated_devices())

    machine.assert_no_drive_contact()


def test_simulation_holds_back_every_question_to_a_drive(machine):
    process.set_simulation(True)

    for command in ("hdparm -I /dev/sda", "nvme id-ctrl /dev/nvme0", "smartctl -a /dev/sda", "blkid"):
        assert process.run(command.split()).skipped
    assert not process.run(["dmidecode", "-s", "system-serial-number"]).skipped


# --------------------------------------------------------------------------
# What is left behind
# --------------------------------------------------------------------------

@pytest.mark.parametrize("mode", ["--dry-run", "--simulate"])
def test_no_certificate_is_written_for_a_rehearsal(machine, monkeypatch, capsys, tmp_path, mode):
    """It would carry a serial number, "Success" and a seal, for no erase."""
    method = METHODS_BY_KEY["ata-secure-erase"]
    device = dataclasses.replace(_drive_for(method), simulated=mode == "--simulate")
    monkeypatch.setattr(discovery, "discover_devices", lambda **_kwargs: [device])

    status = cli.main(
        [mode, "erase", "--device", device.path, "--method", method.key,
         "--certificate-dir", str(tmp_path), "--yes-i-am-sure"]
    )  # fmt: skip

    output = capsys.readouterr().out
    assert status == 0
    assert list(tmp_path.iterdir()) == []
    assert "ERASED (" not in output.replace("NOT ERASED (", "")
    assert "No certificate" in output


def test_the_certificate_code_refuses_a_rehearsal(machine, monkeypatch, tmp_path):
    from zeroize.certificate import RehearsalError, issue_certificate

    process.set_dry_run(True)
    method = METHODS_BY_KEY["ata-secure-erase"]
    summary = _erase(_drive_for(method), method, monkeypatch)

    assert summary.rehearsal == "dry run"
    assert summary.results[0].result_word == "Not erased"
    with pytest.raises(RehearsalError):
        issue_certificate(summary, Settings(), output_directory=tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_a_rehearsal_stays_one_after_the_switch_is_turned_off(machine, monkeypatch):
    """The record says what happened then, not which mode is on now."""
    process.set_dry_run(True)
    method = METHODS_BY_KEY["ata-secure-erase"]
    summary = _erase(_drive_for(method), method, monkeypatch)
    process.set_dry_run(False)

    assert summary.rehearsal == "dry run"


def test_a_real_erase_is_not_a_rehearsal(machine, monkeypatch):
    method = METHODS_BY_KEY["ata-secure-erase"]
    summary = _erase(_drive_for(method), method, monkeypatch)

    assert summary.rehearsal == ""
    assert summary.results[0].result_word == "Erased"


@pytest.fixture
def window_class(monkeypatch):
    """The window's methods, without GTK, which the test machines don't have."""

    class Widget:
        """Stands in for every GTK class the interface derives from."""

    def namespace():
        module = MagicMock()
        for name in ("ApplicationWindow", "Application", "Box", "ListBoxRow", "Window"):
            setattr(module, name, type(name, (Widget,), {}))
        return module

    modules = {"gi": MagicMock(), "gi.repository": MagicMock()}
    for name in ("Adw", "Gdk", "Gio", "GLib", "GObject", "Gtk", "Pango"):
        setattr(modules["gi.repository"], name, namespace())
    for name, module in modules.items():
        monkeypatch.setitem(sys.modules, name, module)
    before = set(sys.modules)
    yield importlib.import_module("zeroize.ui.main_window")
    for name in set(sys.modules) - before:
        if name.startswith("zeroize.ui"):
            del sys.modules[name]


@pytest.mark.parametrize("switch", ["set_dry_run", "set_simulation"])
def test_the_unfreeze_button_only_explains_itself(machine, monkeypatch, window_class, switch):
    getattr(process, switch)(True)
    shown = []
    monkeypatch.setattr(window_class, "show_message", lambda _w, *text, **_k: shown.append(text))
    window = MagicMock()

    window_class.MainWindow._on_unfreeze_clicked(window, _real(_frozen_sata()))

    window._start_unfreeze.assert_not_called()
    window._prompt_suspend.assert_not_called()
    assert "nothing was detached" in shown[0][1]
    machine.assert_untouched()


@pytest.mark.parametrize("mode, detaches", [("", True), ("dry run", False), ("simulation", False)])
def test_the_first_scan_unfreezes_only_for_real(
    machine, monkeypatch, window_class, mode, detaches
):
    process.set_dry_run(mode == "dry run")
    process.set_simulation(mode == "simulation")
    asked = {}
    monkeypatch.setattr(window_class, "discover_devices", lambda **kwargs: asked.update(kwargs))
    thread = MagicMock(side_effect=lambda target, **_kwargs: MagicMock(start=target))
    monkeypatch.setattr(window_class, "threading", MagicMock(Thread=thread))
    window = MagicMock(_first_scan=True, _simulate=mode == "simulation", _settings=Settings())

    window_class.MainWindow.refresh_devices(window)

    assert asked["auto_unfreeze"] is detaches


def test_the_window_shows_a_rehearsal_as_one(machine, monkeypatch, window_class):
    process.set_dry_run(True)
    method = METHODS_BY_KEY["ata-secure-erase"]
    summary = _erase(_drive_for(method), method, monkeypatch)
    window = MagicMock()
    issue = MagicMock()
    monkeypatch.setattr(window_class, "issue_certificate", issue)

    window_class.MainWindow._on_run_finished(window, summary)

    issue.assert_not_called()
    window._result_view.show_result.assert_not_called()
    window._result_view.show_rehearsal.assert_called_once_with(
        mode="dry run", serials=["TEST-SERIAL"], problems=[]
    )
