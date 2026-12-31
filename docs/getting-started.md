# Getting Started

Got a stack of old drives and nothing to show that they were wiped? Zeroize erases them and gives you a PDF record of what happened.

This page takes you from a download to a running program. Once it's running, read [Erasing Drives](erasing-drives.md) before you erase anything.

> [!CAUTION]
> Erasing is **permanent**. There is no undo, no recycle bin and no recovery. Writing the live image to a USB stick also destroys everything on that stick.

## Choose a Download

All files are on the [releases page](https://github.com/CodyRWhite/Zeroize/releases). The names below are from version 1.1.0.

| You want | Download |
|---|---|
| To boot a machine from USB and erase its drives | `zeroize-live-bookworm-amd64-usb.img.xz` |
| A plain ISO image, with no partition for certificates | `zeroize-live-bookworm-amd64.iso` |
| To install on Debian or Ubuntu | `zeroize_1.1.0_all.deb` |
| To install on Fedora or openSUSE Tumbleweed | `zeroize-1.1.0-1.noarch.rpm` |

For most jobs you want the USB image. It boots to a desktop with Zeroize already running, and it has a partition called `ZEROIZE-OUT` where certificates, logs and diagnostics are saved. There's nothing to install on the machine.

That partition is the third one on the stick, and Windows can read it.

## Write the Live Image

Use a plain USB flash drive. SSDs in USB enclosures often lose writes or return bad reads, which looks like a broken image.

### On Windows

1. **Open Rufus** and choose the stick under **Device**. Check that it's the right one.
2. **Select the `.img.xz` file.** Rufus reads it without unpacking.
3. **Press Start.**
4. **Choose "Write in DD Image mode"** when Rufus asks, not the ISO Image mode it suggests first.
5. **Accept the warning** that all data will be destroyed.
6. **Eject the stick safely** before you pull it out. Windows may still be writing.

Windows may then offer to format part of the stick. **Say no.** The boot part uses a format Windows can't read.

Do **not** change the partitions with `diskpart` or Disk Management. It rewrites the partition table and the stick stops booting.

### On Linux

Check the device name twice with `lsblk`. `dd` overwrites whatever you name, **including the drive you're working from**.

```sh
unxz zeroize-live-bookworm-amd64-usb.img.xz
sudo dd if=zeroize-live-bookworm-amd64-usb.img of=/dev/sdX bs=4M status=progress oflag=sync
```

Replace `/dev/sdX` with the stick.

### Check the Download

Each image has a `.sha256` file beside it on the releases page. For the USB image, run this before unpacking:

```sh
sha256sum -c zeroize-live-bookworm-amd64-usb.img.xz.sha256
```

For the ISO, print its checksum and compare it with the one in the `.sha256` file:

```sh
sha256sum zeroize-live-bookworm-amd64.iso
```

### Check the Written Stick

On Windows, [a PowerShell script](../tools/Verify-UsbMedium.ps1) reads the stick back and compares it with the ISO. Download the `.iso` for this, run the script in an elevated PowerShell, and do it **before the first boot**:

```powershell
.\Verify-UsbMedium.ps1 -IsoPath .\zeroize-live-bookworm-amd64.iso
```

A stick written from the USB image reports that **only the boot sector differs**. That's expected, because the image lists its extra partition there. The [live image guide](../packaging/iso/README.md#verify-the-stick-every-time) explains more.

## Boot It

The image boots with Secure Boot on. If the machine refuses it, the usual reason is that the firmware trusts Microsoft's Windows certificate but not the third-party one. See [the machine won't boot the stick](troubleshooting.md#the-machine-wont-boot-the-stick).

The desktop logs in by itself and Zeroize starts a few seconds later. If you close it, start it again from the desktop icon.

There's no password prompt, because the live account has no password. That rule is only on the live image, never in the packages.

- **The certificate partition grows** from 1 GB to fill the stick on the first boot, up to 32 GB. Give it a moment.
- **SATA drives may be detached and re-attached** on the first scan, to unfreeze them. That changes no data. See [frozen drives](troubleshooting.md#a-sata-drive-is-frozen).

> [!TIP]
> Booted from the `.iso`? Then there's no `ZEROIZE-OUT` partition and certificates are kept in memory, **lost at power off**. Plug in a second stick formatted FAT32 or exFAT and labelled `ZEROIZE-OUT`.

## Install on a Linux System

Debian or Ubuntu:

```sh
sudo apt install ./zeroize_1.1.0_all.deb
```

Fedora or openSUSE Tumbleweed:

```sh
sudo dnf install ./zeroize-1.1.0-1.noarch.rpm     # Fedora
sudo zypper install ./zeroize-1.1.0-1.noarch.rpm  # openSUSE Tumbleweed
```

Start **Zeroize Drive Wiper** from the applications menu. It runs as root through `pkexec`, so you're asked to authenticate.

An installed system protects only the drives it's using. **Every other drive in the machine can be erased**, including a second operating system or a data drive that happens not to be mounted.

### Upgrade or Remove

An upgrade keeps your `/etc/zeroize/config.json`. On Debian and Ubuntu, `apt remove` keeps the settings and logs, while `apt purge` **deletes `/etc/zeroize` and the logs in `/var/log/zeroize`**. Copy out any log you still need first.

## Requirements

- **Linux on x86-64**, with `python3` 3.11 or newer. Debian 12, Ubuntu 24.04, Fedora 40 and openSUSE Tumbleweed have what the packages ask for. On anything older, use the live USB.
- **For the window:** GTK 4.8+, libadwaita 1.2+ and PyGObject. The command line needs none of them.
- **For the certificate:** ReportLab. The packages take it, and everything else, from your distribution. Nothing is bundled.
- **Tools:** `nvme-cli`, `hdparm`, `sg3_utils`, `util-linux` and `udev`. `dmidecode`, `smartmontools` and `parted` are recommended.
- **Root.**

## Build It Yourself

From a copy of the repository:

```sh
python3 build.py deb   # needs dpkg-deb
python3 build.py rpm   # needs rpmbuild
python3 build.py iso   # needs live-build on Debian or Ubuntu, and root
```

The results land in `build/dist/`. [Building and development](building.md) has the details, and the [live image guide](../packaging/iso/README.md) covers building the image, including the size of the certificate partition.
