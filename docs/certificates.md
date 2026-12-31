# Certificates

Sooner or later someone asks what happened to that old drive. The certificate is your answer: a PDF that says which drives were in the run, what was done to them and how it went.

Every real run writes one, also when a drive fails. Erase several drives together and one file covers them all. A dry run or a simulation erases nothing, so it writes no certificate.

## Certificate or Report

| File name starts with | Means |
|---|---|
| `Certificate-` | Every drive in the run succeeded |
| `Report-` | At least one drive didn't. It is **not** a certificate of erasure |

The name also holds the serial numbers, the outcome (`Success`, `Partial` or `Failed`) and the date and time:

```text
Certificate-DD56419883A62-Success-2026-07-30-10-08-22.pdf
```

With several drives, every serial number goes into the name:

```text
Certificate-DD56419883A62_Y0V0A01ATU18-Success-2026-09-26-14-22-05.pdf
```

With more than four serial numbers the name shows the first four and how many more there are, as in `..._and-8-more`. A very long name is shortened further. The document and the `.json` file still list every drive.

The heading inside says the same thing: **ERASE CERTIFICATE**, **ERASE REPORT - PARTIALLY CERTIFIED** or **ERASE REPORT - NOT CERTIFIED**.

## What Is in It

- An identifier for the certificate.
- Your organisation details, the operator, the computer, and the date and time.
- A table of every drive with its device, product, serial number, capacity, method and result.
- For each drive: the method, standard, passes, verification, times, errors and the partition layout it had before.
- Details of the computer.
- An appendix of the commands run.

The partition layout and the appendix can be turned off.

Beside the PDF, Zeroize writes a `.json` file with the same run for other systems to read, and a `.log` copy of the log. Each can be turned off in the [settings](command-line.md#settings).

## Where It Is Saved

The first of these that applies:

1. The folder in `certificate.output_directory`, if you set one.
2. `Zeroize Certificates` on a mounted, writable volume labelled `ZEROIZE-OUT`.
3. `Zeroize Certificates` in the home folder of the person who started Zeroize.
4. A fallback under `/var/lib/zeroize`.

Zeroize matches the volume by its filesystem label, not by a device path, so the disk or port doesn't matter. If more than one volume has the label, the first writable one found is used. The live boot medium is never chosen, even if it carries the label: it can't be written to, and finding that out after an erase would be too late.

> [!TIP]
> **A second USB stick makes a good destination.** Format it as FAT32 or exFAT, label it `ZEROIZE-OUT` and plug it in. Certificates, logs and diagnostics go to it instead of to memory, and they leave with the stick rather than with the machine. This is the answer when you boot from the `.iso`, or when the boot stick is write-protected.

On the live image, the home folder is in memory. **Anything saved there is gone at power off.** The result screen shows the full path, so check it before you shut down. A `READ ME FIRST.txt` in the live session's `Zeroize Certificates` folder says to copy the files off.

The command line option `--certificate-dir` picks a folder for one run.

## Put Your Organisation on It

Zeroize carries no organisation's brand. The certificate says who did the erase, and that comes from your settings. Edit `/etc/zeroize/config.json`:

```json
{
  "organisation": {
    "name": "Contoso Asset Disposal",
    "department": "IT Operations",
    "address_lines": ["1200 Industrial Parkway", "Burlington, ON L7L 5H9"],
    "contact_email": "itad@contoso.example",
    "customer": "Northwind Traders",
    "reference": "WO-2026-04417"
  }
}
```

Blank fields are left off. A per-person file at `~/.config/zeroize/config.json` wins over this one, key by key. See [Settings](command-line.md#settings). The packages mark `/etc/zeroize/config.json` as a configuration file, so an upgrade doesn't overwrite your changes.

On the live USB, an edit made in the running session is **gone after a restart**. Make it before you erase, each time you boot.

## What to Keep Private

Certificates, logs and diagnostics hold serial numbers, computer details and the names you entered. Share them with the same care as other asset records.
