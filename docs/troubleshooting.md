# Troubleshooting

Something not working? Most of the time it's the drive or the computer being careful, which is annoying but usually fixable. Find your problem below and work through it from the top.

## A SATA Drive Is Frozen

Many computers lock the ATA security commands at startup, which blocks Secure Erase. It's a sensible thing for a BIOS to do, since it stops malware locking or wiping a disk. There's no command to unfreeze a drive: only a power or bus reset clears it.

Zeroize tries to cause one without opening the machine, in two steps:

1. **Detach and re-attach,** automatically on the first scan before the list is drawn, or with **Try to unfreeze**. Zeroize removes the drive through sysfs and rescans every SCSI host, which takes a few seconds. To skip the automatic step, set `safety.auto_unfreeze_on_scan` to `false`.
2. **A three second suspend,** only if you agree. It is never automatic, because a suspend also cuts power to the USB controller. The screen goes blank and the machine wakes by itself. **Every drive is affected**, and no erase may be running. On the live USB, the stick can come back under another name, and then the session stops responding and needs a restart. Machines without the "deep" sleep state can't do this.

A drive can come back under another name, so check the serial number again. If it stays frozen, ATA Sanitize, TRIM and software overwrite still work, because the freeze doesn't block them.

On the command line, `zeroize unfreeze` suspends only if you add `--suspend`.

## An NVMe Drive Refuses Sanitize

Some firmware refuses Sanitize until the machine has been suspended. Format is unavailable then too. Use **Unfreeze (suspends this machine)**, or:

```sh
sudo zeroize unfreeze --device /dev/nvme0n1 --suspend
```

## The Erase Says Access Denied

The drive is refusing the command. Usually its own encryption lock (TCG Opal) is on, or the namespace is write protected, and that has to be cleared first. A PSID revert, using the code on the drive's label, clears an Opal lock and **destroys all data on the drive**. Use the maker's tool or your usual Opal tool for it.

## A Drive Is Locked After an Interrupted Erase

ATA Secure Erase sets a password on the drive, then erases, which removes it. If that is interrupted, the drive stays locked. The password is always `Zeroize`, and the log records it:

```sh
sudo hdparm --user-master u --security-disable Zeroize /dev/sdX
```

Replace `/dev/sdX` with the locked drive. Unlocking does **not** mean it was erased, so erase it again.

## A Method Is Missing

Press the information button on the drive to read why. Common reasons:

- **The drive doesn't support it.** Many NVMe drives have no Sanitize.
- **The drive is behind a USB enclosure.** Most don't pass NVMe commands through. Connect the drive directly.
- **The drive is eMMC or an SD card.** Only software overwrite applies.
- **The drive is in hardware RAID.** Zeroize erases the volume the controller shows and can't reach the member drives.
- **The drive is failing and read-only.** No erase method can work on it. If the data matters, destroy the drive physically.

## A Drive Was Refused at the Start

If the report says the device nodes changed or the serial number can't be found, the drive moved since the last scan. Rescan, check the serial number against the label, and start again.

## The Certificate Couldn't Be Written

The drives were still processed, and the results are in the log. There's no command to write the certificate again, so save the log before you shut down. Before the next run, check that the certificate volume or folder is mounted and writable. See [where certificates are saved](certificates.md#where-it-is-saved).

## The Window Doesn't Open

- **"Zeroize must run as root":** start it from the applications menu, or with `sudo`.
- **"The graphical interface is unavailable":** install the GTK 4 and libadwaita Python bindings. `sudo zeroize list` works without them.

## The Machine Won't Boot the Stick

With Secure Boot on, the firmware must allow the third-party **Microsoft UEFI CA**. The similarly named Windows UEFI CA signs only Windows. The third-party one is off by default on a growing number of machines, particularly HP business hardware and anything prepared for Device Guard.

| Maker | Where to look |
|---|---|
| HP | **Security** > **Secure Boot Configuration**, **Microsoft UEFI CA 2023** or **Enable MS UEFI CA key**. If the boxes won't change, set a BIOS administrator password first |
| Dell | **Allow Microsoft UEFI CA** |
| Lenovo | **Allow Microsoft 3rd Party UEFI CA** |

If your policy forbids that, you can turn Secure Boot off for the wipe.

If the stick boots and then stops at an `(initramfs)` prompt, write it again to a plain USB flash drive and [check it](getting-started.md#check-the-written-stick).

## Collect Diagnostics

Press the export button in the window's top bar, or run `sudo zeroize diagnostics`. It saves logs, system details and each drive's own status into `Zeroize Diagnostics` on the `ZEROIZE-OUT` volume. Without that volume they go to the home folder of the account Zeroize runs as, usually `/root`.

Each export holds:

```text
README.txt     what this is, and every drive detected
logs/          Zeroize's own logs
system/        lsblk, blkid, findmnt, dmesg, lspci, lsusb, kernel command line and more
drives/        per drive: nvme id-ctrl, sanitize-log, smart-log, id-ns, list-ns,
               or hdparm -I and smartctl -a
journal/       systemd journal for the boot-time services, and the whole boot
config.json    one settings file
```

On the live image, do this **before** you shut down, because the logs are kept in memory.

The export holds serial numbers and the computer's name. Its `config.json` is a copy of one settings file, not the merged settings. Use `sudo zeroize config` for those.

Logs are in `/var/log/zeroize/`, one file per run. Zeroize keeps the newest 60 and deletes those older than a year, so copy out any you have to keep.

## Remote Access on the Live Image

The live image has an SSH server that is **off** unless you ask for it. To turn it on, attach a FAT32 stick labelled `DIAGS` with your public key in a file called `authorized_keys`, then boot.

- **Log in as `root`** with the matching key. Password logins are off.
- **Find the address** in `ssh-access.txt`, which the live system writes to that stick once it has a network connection, along with the host key fingerprints.

> [!WARNING]
> Whoever holds that key has full control of the machine and its drives. Attach such a stick only on purpose, and remove it from machines that don't need it.

## Report a Problem

Open an issue on the [project page](https://github.com/CodyRWhite/Zeroize/issues). Remove serial numbers and names from anything you attach.
