<div align="center">

<img src="docs/assets/zeroize-banner.png" alt="Zeroize Drive Wiper" width="760">

**Purge-grade drive erasure with proof, for Linux.**

[![CI](https://github.com/CodyRWhite/Zeroize/actions/workflows/ci.yml/badge.svg)](https://github.com/CodyRWhite/Zeroize/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/CodyRWhite/Zeroize?style=flat-square&color=FF6B1A)](https://github.com/CodyRWhite/Zeroize/releases/latest)
[![License: MIT](https://img.shields.io/badge/License-MIT-FF6B1A?style=flat-square)](https://github.com/CodyRWhite/Zeroize/blob/main/LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-16181D?style=flat-square&logo=python&logoColor=white)](#requirements)
[![GTK 4](https://img.shields.io/badge/GTK-4.8%2B-16181D?style=flat-square&logo=gtk&logoColor=white)](#requirements)
[![NIST SP 800-88r1](https://img.shields.io/badge/NIST-SP%20800--88r1-FF6B1A?style=flat-square)](https://github.com/CodyRWhite/Zeroize/wiki/Erase-Methods)
[![Packaging](https://img.shields.io/badge/deb%20%7C%20rpm%20%7C%20live%20ISO-16181D?style=flat-square&logo=debian&logoColor=white)](#installing)
[![Secure Boot](https://img.shields.io/badge/Secure%20Boot-shim%20signed-FF6B1A?style=flat-square)](#bootable-live-usb)

</div>

You've got drives to get rid of, and someone is going to ask you to prove they were wiped. Zeroize finds the attached drives, erases the ones you select, and hands you one PDF certificate for the run: what was destroyed, how, and on which machine.

- **The right method for each drive.** Zeroize offers only what the drive says it accepts, and shows why the rest are unavailable.
- **A guard on the running system.** The drives it's using, and the live stick, can't be selected.
- **Proof that's honest.** A failed drive makes a report, not a certificate of erasure.
- **Window or command line**, plus test modes that erase nothing.

<div align="center">
<img src="docs/images/wiki/overview.svg" alt="How a run goes: find the drives, pick a method, confirm, erase, verify, then write the certificate." width="640">
</div>

## Before You Erase

> [!CAUTION]
> **Erasing is permanent.** It destroys every partition and file on the drive, and nobody can get them back. Match each serial number to the label on the physical drive.

- **Not everything is protected.** Only drives the running system is using are blocked. A second operating system, backups or an unmounted RAID or pool member **can be erased**. On unusual storage layouts, ZFS for example, don't count on the system drive being detected. With `safety.allow_mounted_devices` on, mounted data drives are unmounted and erased too.
- **The command line starts at once.** `zeroize erase` with `--yes-i-am-sure` shows no list and asks for no typed word.
- **Stopping doesn't stop a firmware erase.** Sanitize, Format, Secure Erase and TRIM carry on once started. A stopped overwrite leaves a drive only partly erased.
- **Overwriting flash can't reach every cell.** On SSDs and NVMe drives, use the drive's own erase command where it has one.
- **An interrupted ATA Secure Erase can leave the drive locked.** The password is always `Zeroize`. Unlock it, then erase it again, because unlocking does **not** erase it:

  ```sh
  sudo hdparm --user-master u --security-disable Zeroize /dev/sdX
  ```

## Installing

Get the files from the [releases page](https://github.com/CodyRWhite/Zeroize/releases).

```sh
sudo apt install ./zeroize_1.1.0_all.deb           # Debian, Ubuntu
sudo dnf install ./zeroize-1.1.0-1.noarch.rpm      # Fedora
sudo zypper install ./zeroize-1.1.0-1.noarch.rpm   # openSUSE Tumbleweed
```

Then start **Zeroize Drive Wiper** from the applications menu.

### Bootable Live USB

The live image boots to a desktop with Zeroize already running. Write `zeroize-live-bookworm-amd64-usb.img.xz` to a plain USB flash drive. On Windows use **Rufus** and pick **DD Image mode**. On Linux:

```sh
unxz zeroize-live-bookworm-amd64-usb.img.xz
sudo dd if=zeroize-live-bookworm-amd64-usb.img of=/dev/sdX bs=4M status=progress oflag=sync
```

> [!WARNING]
> **Writing the stick destroys everything on it.** Check the device name twice with `lsblk`: `dd` overwrites whatever you name, **including the drive you're working from**.

- **Keep the certificates.** The USB image saves them to its `ZEROIZE-OUT` partition. The `.iso` has no such partition, so without a second stick labelled `ZEROIZE-OUT` they are **lost at power off**.
- **Don't change the stick's partitions** with `diskpart` or Disk Management. It stops booting.
- **Secure Boot** needs the third-party **Microsoft UEFI CA** allowed in firmware, not only the Windows one. See [the machine won't boot the stick](https://github.com/CodyRWhite/Zeroize/wiki/Troubleshooting#the-machine-wont-boot-the-stick).

## Requirements

- Linux on x86-64, run as root.
- Python 3.11 or newer. The packages suit Debian 12, Ubuntu 24.04, Fedora 40 and openSUSE Tumbleweed. On anything older, use the live USB.
- GTK 4.8+, libadwaita 1.2+ and PyGObject for the window. The command line needs none of them.

## Known Limitations

- **USB-to-NVMe enclosures** often don't pass NVMe commands through, so no NVMe method is offered. Connect the drive directly, or use a software overwrite.
- **eMMC and SD media** can be overwritten, but have no firmware purge command.
- **Hardware RAID volumes** are erased as the controller presents them. Zeroize can't reach the member drives.

## Guides

| Guide | What it's for |
|---|---|
| [Getting Started](https://github.com/CodyRWhite/Zeroize/wiki/Getting-Started) | Downloads, the live stick, checks and installing |
| [Erasing Drives](https://github.com/CodyRWhite/Zeroize/wiki/Erasing-Drives) | What is protected and the steps of a run |
| [Erase Methods](https://github.com/CodyRWhite/Zeroize/wiki/Erase-Methods) | What each method is and its limits |
| [Certificates](https://github.com/CodyRWhite/Zeroize/wiki/Certificates) | What the PDF says and where it's saved |
| [Command Line and Settings](https://github.com/CodyRWhite/Zeroize/wiki/Command-Line-and-Settings) | Commands, test modes and every setting |
| [Troubleshooting](https://github.com/CodyRWhite/Zeroize/wiki/Troubleshooting) | Frozen or locked drives, boot problems, diagnostics |
| [Live image](https://github.com/CodyRWhite/Zeroize/blob/main/packaging/iso/README.md) | Building, writing and checking the image |

## Building

```sh
python3 build.py deb   # needs dpkg-deb
python3 build.py rpm   # needs rpmbuild
python3 build.py iso   # needs live-build on Debian or Ubuntu, and root
```

[Building and development](https://github.com/CodyRWhite/Zeroize/blob/main/docs/building.md) covers containers, WSL and the tests. The [architecture notes](https://github.com/CodyRWhite/Zeroize/blob/main/docs/OVERVIEW.md) explain the design.

## Contributing, Security and License

- **Contributing:** bug reports and fixes are welcome. Read [CONTRIBUTING.md](https://github.com/CodyRWhite/Zeroize/blob/main/CONTRIBUTING.md) first.
- **Security:** report problems in private, as [SECURITY.md](https://github.com/CodyRWhite/Zeroize/blob/main/SECURITY.md) says.
- **License:** [MIT](https://github.com/CodyRWhite/Zeroize/blob/main/LICENSE).
