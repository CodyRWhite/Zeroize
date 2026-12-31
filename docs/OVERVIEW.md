# Zeroize Architecture

Curious how the pieces fit, and why they're arranged this way? This is the page.
For what the tool does and how to use it, see the [README](../README.md) and the [user guides](INDEX.md#guides).

## The Shape of a Run

```
discovery  ──>  gating  ──>  confirmation  ──>  engine  ──>  certificate
   │              │              │                │              │
 lsblk         methods.py    dialogs.py       engine.py       pdf.py
 nvme-cli      capability    typed phrase     preflight       naming.py
 hdparm        registers     per-drive list   + threads       JSON sidecar
 DMI           decide what   of serials       + interlocks
               is offered
```

Each stage hands the next a finished object and stops caring:

1. **Discovery** produces a list of `Device`. Every fact about a drive is read
   once, here, and nothing downstream asks the hardware again.
2. **Gating** turns a `Device` into a list of `MethodAvailability`: every
   method, whether this drive supports it, and if not, why not.
3. **Confirmation** turns the operator's selection into `(Device, EraseMethod)`
   pairs.
4. **The engine** turns each pair into an `EraseResult`, and the batch into a
   `RunSummary`.
5. **The certificate** renders a `RunSummary`. It never touches hardware, so a
   certificate can be re-issued from a saved run with the drive long gone.

## Layout

```text
zeroize/
  branding.py          the palette and the mark, as vector geometry
  config.py            layered configuration, including the organisation block
  models.py            the data model shared by every layer
  process.py           the single choke point for external commands
  diagnostics.py       one-shot collection of logs, drive state and system info
  discovery/           lsblk, nvme-cli, hdparm, DMI - and the protection flag
  erase/               the method catalogue, the gating rules, the engine
  certificate/         the PDF and its JSON sidecar
  ui/                  GTK 4 / libadwaita
packaging/
  iso/                 live-build wrapper, GRUB theme, Plymouth theme, hooks
  share/               .desktop, polkit policy, AppStream metainfo, launcher
build.py               the single build entrypoint
```

## Layering

```
        ui/  ────────────────┐        GTK 4 / libadwaita
                             │        imports everything below
  certificate/  ─────────────┤        ReportLab only
        erase/  ─────────────┤        the catalogue, gating, engine
     discovery/  ────────────┤        lsblk, nvme-cli, hdparm, DMI
  models · config · process · logging · paths · branding
```

Nothing below `ui/` imports it. That's why `zeroize list` and `zeroize erase`
work over SSH on a machine with no desktop stack, and why the destructive code
paths can be tested without a display.

`process.py` is the only module that runs an external command. Everything goes
through it, which buys three things scattered `subprocess.run` calls wouldn't:

- A complete audit trail, written *before* each command runs.
- One global dry-run switch.
- Consistent handling of a missing tool.

## Key Decisions

### Capability Registers Decide What Is Offered

Nothing is inferred from a drive's name, vendor or transport. NVMe drives are
judged by `OACS`, `FNA` and `SANICAP`, ATA drives by the `hdparm -I` security
block.

A method a drive didn't claim to support is never offered. Unsupported methods
are shown with their reason rather than hidden, because an operator who can't
see why an option vanished will assume the tool is broken.

### The Safety Interlock Is Based on What Is Mounted

Not on device names. On a live USB the boot medium is often `/dev/sda` while the
target is `/dev/nvme0n1`, and guessing by name gets that exactly backwards.
`_protection_reason` walks the whole child tree, so root on LVM on LUKS on a
partition still protects the physical drive underneath.

### The Confirmation Asks for a Typed Word

A second "Are you sure?" button teaches people to click twice without reading. Typing doesn't.

### The Engine Re-Checks Everything

`_preflight` runs right before any command and repeats checks the interface
already made. The scan could be minutes old, a drive could have been hot-plugged,
and being wrong can't be undone.

### Overwrite Is Written Here, Not Handed to `dd`

`dd` would work, but it reports progress only when it finishes, can't be
cancelled promptly, and gives no way to verify against what was actually
written. The internal writer records a SHA-256 of each block that will later be
sampled *as it writes it*.

Verification then compares against what was sent to the platter, not the pattern that was meant to be sent. That's the difference
between catching a drive that ignored the write and missing it.

### Verification Is Reported Honestly

A firmware erase can't be verified against an expected pattern, because the
specification doesn't say what a drive must return afterwards.

So the check is the one that means something: sample the device and confirm that
no partition table, filesystem superblock, LVM or LUKS header survived. The
certificate says "no recoverable structures found in N% of the device, sampled",
because that is true. "100% verified" wouldn't be.

### Cancellation Admits Its Limits

Software overwrites stop between blocks. Firmware commands can't be interrupted
by design (the drive is unusable until they finish), so cancel there means "stop
waiting and report". The interface says so rather than implying otherwise.

## Threading

The engine runs one thread per drive, bounded by `erase.max_concurrent_jobs`.
Firmware commands spend nearly all their time waiting on a controller, so four
drives take barely longer than one. Software overwrites compete for bus
bandwidth, which is why the limit is configurable and defaults low.

`run_with_heartbeat` exists because `nvme format` and `hdparm --security-erase`
block for minutes or hours with no output. It runs the command on its own thread
and ticks a callback meanwhile, so the interface keeps showing elapsed time.
Abandoning the wait never kills the command: a half-finished firmware erase is
worse than a finished one.

Every progress report crosses into the main loop through a single
`GLib.idle_add` in `MainWindow._on_progress_from_worker`. With one boundary
instead of a rule for every caller, an implementation can't forget it. Touching
GTK from a worker thread causes crashes that surface minutes into an
irreversible operation.

## Per-File Documentation

There's no `docs/<file>.md` for each source file, and that's on purpose.

Every module carries a long docstring covering what it does, why it's arranged
that way, and the traps specific to it. A parallel tree of Markdown restating
them would drift out of step with the code on the first change. The [file
index](INDEX.md) maps each file to its purpose and points at the docstring.

## Testing

The tests need no hardware. The simulated device set in
`discovery/simulation.py` covers the awkward capability combinations on purpose.
It has Format NVM without Sanitize, Sanitize without Format, neither, a
BIOS-frozen SATA disk, a spinning disk, and a protected system disk.

The tests that matter most are in `test_nvme.py`. They cover the two failure
modes that are *silent*.

One is a multi-namespace format that erases half a
drive while reporting success. The other is a failed sanitize read as a
successful one because it had stopped running.
