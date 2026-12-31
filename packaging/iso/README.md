# The Zeroize Live Image

Boot a USB stick, get a desktop with Zeroize already installed and a launcher
waiting. Nothing is written to the machine's own drives, which is the point: the
tool that erases a drive shouldn't need the drive it's erasing.

## Building

Only want to use the image? Download it from the
[releases page](https://github.com/CodyRWhite/Zeroize/releases) and skip to
[Writing It to a USB Stick](#writing-it-to-a-usb-stick).

To build it you need a Debian or Ubuntu host (or container) with `live-build` and
`xorriso`, root privileges, and network access to the Debian archive. It takes
15-40 minutes and downloads around 1.5 GB.

```sh
python3 build.py iso
```

That builds the `.deb` first and hands it to the ISO build. To run only the ISO
stage against an existing package:

```sh
sudo packaging/iso/build-iso.sh build/dist/zeroize_1.1.0_all.deb build/dist
```

In a container:

```sh
docker run --rm --privileged -v "$PWD":/src -w /src debian:12 \
  bash -c 'apt-get update && apt-get install -y live-build xorriso && \
           packaging/iso/build-iso.sh build/dist/zeroize_1.1.0_all.deb build/dist'
```

`--privileged` is needed because `live-build` mounts `/proc` and loop devices
inside the chroot it assembles.

### From Windows, Using WSL

WSL2 builds the image fine, because it runs a real Linux kernel with loop
devices, mount namespaces and working chroot semantics. **WSL1 can't**: it has no
kernel, so `debootstrap` can't create device nodes and the chroot stage fails.
Check with `wsl -l -v` and convert if needed:

```powershell
wsl --install -d Debian          # if WSL is not installed at all
wsl --set-version Debian 2       # if the distribution is on version 1
```

Then, inside the distribution:

```sh
sudo apt update
sudo apt install -y live-build xorriso dpkg-dev python3

# Build the .deb first. The repo can stay on the Windows drive for this part.
cd /mnt/d/src/Zeroize          # your own clone, here D:\src\Zeroize in Windows
python3 build.py deb

# Build the ISO. The scratch tree must be on the Linux filesystem.
sudo WORK_DIR=/var/tmp/zeroize-iso packaging/iso/build-iso.sh \
    build/dist/zeroize_1.1.0_all.deb build/dist
```

**The one trap:** the build tree must never live on `/mnt/c`, `/mnt/d` or any
other Windows drive.

DrvFs can't represent the ownership, setuid bits, symlinks and device nodes
`debootstrap` needs. The chroot stage then fails partway through with confusing
permission errors, thirty minutes into a build that looked like it was working.
The script's default `WORK_DIR` is already on the Linux filesystem, it refuses a
`WORK_DIR` under `/mnt/`, and it warns if the Linux filesystem has under 15 GB
free.

Reading the `.deb` from `/mnt/d` and writing the finished ISO back to `/mnt/d`
are both fine. Those are plain file copies, not a chroot.

Two other things worth knowing about WSL here:

- **Disk space.** The scratch space comes out of the distribution's virtual
  disk, which grows on demand but doesn't shrink. After a few builds, reclaim it
  with `wsl --manage <distro> --resize` or by compacting the VHDX.
- **Docker.** Docker Desktop with the WSL2 backend works just as well and keeps
  the mess inside a container. Use the `docker run --privileged` line above from
  a PowerShell prompt, with no separate distribution to set up.

Environment overrides:

| Variable | Default | Notes |
|---|---|---|
| `DISTRIBUTION` | `bookworm` | The base release |
| `ARCHITECTURE` | `amd64` | |
| `WORK_DIR` | `/var/tmp/zeroize-iso-XXXXXX` | Where the chroot is assembled. Not `/tmp`: that's a tmpfs on WSL and on systemd hosts, and 10-15 GB of chroot doesn't belong in RAM. |

`bookworm` is the default rather than something newer because it's the oldest
release Zeroize supports, so an image built on it runs on the widest range of
bench hardware.

## Writing It to a USB Stick

The image is a hybrid ISO: an ISO 9660 filesystem with a real MBR and an EFI
system partition inside it. A byte-for-byte copy to the stick is all it takes,
for both BIOS and UEFI:

```
Disklabel type: dos
Device     Boot Start     End Sectors  Size Id Type
image1     *       64 1941503 1941440  948M  0 Empty              <- the ISO 9660 filesystem
image2            540   10203    9664  4.7M ef EFI (FAT-12/16/32) <- the ESP holding shim + grub
```

### On Windows: Rufus, in DD Image Mode

**Yes, Rufus works.** It's the recommended tool on Windows, and one choice
matters:

1. **Open Rufus** and choose the stick under **Device**.
2. **SELECT** `zeroize-live-bookworm-amd64-usb.img`, the `.img`, not the `.iso`.
   It's the same bootable image with the `ZEROIZE-OUT` certificate partition
   already appended.
3. **Press START.** Leave everything else alone.
4. **Choose "Write in DD Image mode"** when Rufus detects the hybrid image and
   asks how to write it, *not* the ISO Image mode it suggests first.
5. **Accept** the "all data will be destroyed" warning.

**Why DD mode, against Rufus's own recommendation?** Rufus prefers ISO mode
because it leaves the stick writable and usually boots fine. For this tool the
trade goes the other way:

- **DD mode is bit-identical to the image you built.** You can hash the stick and
  match it against the `.sha256` beside the ISO. The tool's whole output is an
  attestation that data was destroyed, so proving the wiping medium wasn't
  altered is worth more than a writable stick.
- **It leaves the signed boot chain exactly as built.** ISO mode rewrites the
  bootloader with Rufus's own, which is a different chain from the
  Microsoft-signed shim described under [Secure Boot](#secure-boot).
- **There's nothing to gain from letting Rufus manage the layout.** The writable
  certificate partition is already in the `.img`, so Rufus has nothing to create.

**After writing, Windows may offer to format part of the stick. Say no.**

The boot portion is an ISO 9660 filesystem, which Windows can't read, so it
reports it as unformatted. That's expected.

The `ZEROIZE-OUT` partition *will* mount normally and get a drive letter. That's
the one certificates land on.

### Verify the Stick. Every Time.

**Do not skip this.** Rufus reports success when the write call returns, which
is not the same as the bytes being on the stick.

A silently bad write gives you a stick that boots, loads its kernel, and then
dies mounting a filesystem whose contents are wrong. It looks like a broken
image and isn't.

In an **elevated** PowerShell:

```powershell
.\tools\Verify-UsbMedium.ps1 -IsoPath .\build\dist\zeroize-live-bookworm-amd64.iso
```

It lists the removable drives, reads back exactly as many bytes as the ISO
contains, and compares them byte for byte. `MATCH` means the medium is a
byte-for-byte copy. Anything else means rewrite it.

That check is also what makes the DD-mode argument real. A stick that hashes
equal to the published image is a wiping medium you can show wasn't altered,
which matters when the certificates it produces are evidence.

To check only that the downloaded ISO is intact:

```powershell
Get-FileHash .\zeroize-live-bookworm-amd64.iso -Algorithm SHA256
Get-Content .\zeroize-live-bookworm-amd64.iso.sha256
```

### Do Not Use an SSD in a USB Enclosure

Write the image to a **plain USB flash drive**. USB-to-SATA and USB-to-NVMe
bridges (JMicron, ASMedia, Realtek) are a recurring source of two failures that
both look like a corrupt image:

* **Writes that never land.** They cache writes and report flushes they haven't
  performed, so the write completes and the data isn't there. Such a bridge
  typically reports `doesn't support DPO or FUA` in the kernel log.
* **Bad reads under load.** Several of them corrupt *reads* under sustained load
  through the UAS driver.

  Small reads succeed (the ISO metadata, the kernel, the initrd), and then the
  first large sequential read of the ~850 MB squashfs comes back wrong. The
  symptom is `Can't find a SQUASHFS superblock on loop0` and a drop to an
  `(initramfs)` prompt.

If you must use one, verify with the script above before booting, and if reads
are the problem add `usb-storage.quirks=VVVV:PPPP:u` to the kernel command line
to disable UAS for that bridge.

The same bridges rarely pass the NVMe admin command set through, so a drive
attached that way only offers the software overwrite methods anyway, never
`nvme format` or `nvme sanitize`.

### Other Windows Tools

| Tool | Verdict |
|---|---|
| **Rufus, DD Image mode** | **Recommended.** Exact copy, signed chain intact, verifiable. |
| Rufus, ISO Image mode | Works, but rewrites the bootloader and the stick no longer matches the published hash. Use only if DD mode fails to boot on a specific machine. |
| balenaEtcher | Fine. It only does DD-style writes, so there's no mode to get wrong. No control over the second partition. |
| **Ventoy** | **Avoid for this image.** Ventoy inserts its own bootloader ahead of shim, so Secure Boot requires enrolling Ventoy's key through MOK on every machine, and the chain that boots is no longer the Debian-signed one this image was verified as. |
| Windows built-in tools | No. `diskpart` and File Explorer can't write a hybrid ISO, and copying the files out doesn't produce a bootable stick. |

### The Certificates Partition Is Already in the Image

Write **`zeroize-live-bookworm-amd64-usb.img`**, not the `.iso`. It's the ISO
byte-for-byte with a FAT32 partition appended, registered as MBR entry 3 and
labelled `ZEROIZE-OUT`. One write gives you a bootable stick *and* the volume
certificates and logs are saved to, which Windows mounts as an ordinary drive
when you plug it back in.

**Do not add a partition with `diskpart`.** A hybrid ISO has a deliberately odd
partition table: a type `0x00` entry, and the EFI partition nested inside its
sector range, alongside a GPT.

Windows doesn't understand that layout and rewrites it when adding a partition,
which breaks the boot. This has been tested and it does break it. The same
applies to resizing from Windows.

Size it at build time to suit your sticks:

```sh
CERT_PARTITION_MB=8192 python3 build.py iso     # 8 GB certificate partition
CERT_PARTITION_MB=0    python3 build.py iso     # plain ISO, no USB image
```

The default is 1024 MB, which holds on the order of 65,000 certificates with
their logs.

To grow it after the fact, do it **from Linux**: from the Zeroize live session
itself, or any other Linux machine. `parted` and `fatresize` are on the image for
exactly this, and unlike Windows they leave alone the partition entries they
weren't asked about:

```sh
parted /dev/sdX resizepart 3 100%
fatresize -s max /dev/sdX3
```

### Adding a Certificates Partition by Hand (Not Recommended)

Only do this if you're writing the plain `.iso` rather than the `-usb.img`, and
only from Linux:

```sh
# sdX is the stick. Entry 3 is free on a freshly written image.
printf 'n
p
3


t
3
c
w
' | fdisk /dev/sdX
mkfs.vfat -F 32 -n ZEROIZE-OUT /dev/sdX3
```

**Never do this from Windows.** `diskpart` and Disk Management rewrite the
hybrid partition table and the stick stops booting.

Rather not repartition at all? A plain second USB stick labelled `ZEROIZE-OUT`
works the same. Plug it in next to the boot stick and Zeroize finds it.

### On Linux

```sh
sudo dd if=build/dist/zeroize-live-bookworm-amd64.iso of=/dev/sdX bs=4M status=progress oflag=sync
```

Replace `/dev/sdX` with the stick. Check it twice with `lsblk` first: `dd` will
overwrite whatever you name, **including the drive you are working from**.

## What Is on It

- **XFCE**, autologin as `zeroize`, no password. XFCE boots faster than GNOME on
  the elderly hardware these images usually run on. A GNOME live session also
  pulls in an installer, a software centre and an online-accounts stack that
  have no business on a wipe appliance.
- **Zeroize**, plus `nvme-cli`, `hdparm`, `sg3-utils`, `smartmontools`,
  `dmidecode`, `gdisk` and `parted`.
- **A desktop launcher** and a menu entry.
- **A polkit rule** that lets the autologin operator run Zeroize without an
  authentication prompt. **This exists only inside the ISO.** The `.deb` and
  `.rpm` never ship it, so an ordinary installation still requires
  authentication.

  On the live image the account has no password, so a prompt couldn't be
  answered and the appliance would be unusable.

## Secure Boot

> [!IMPORTANT]
> **Non-Windows Secure Boot certificates must be enabled in firmware for this
> image to boot with Secure Boot on.** The third-party *Microsoft UEFI CA* is
> what signs Linux shim. The similarly named *Windows UEFI CA* signs only
> Windows. See [If the machine refuses to boot
> it](#if-the-machine-refuses-to-boot-it) below for the distinction and the
> per-vendor steps.

The image boots with Secure Boot enabled. The chain is the standard Debian one:

```
firmware db  ->  shim (bootx64.efi)  ->  grub (grubx64.efi)  ->  vmlinuz
                 Microsoft-signed        Debian-signed          Debian-signed
```

**The 2026 certificate transition is covered.** The Microsoft Corporation UEFI
CA 2011, the third-party CA that has signed shims for over a decade, expired in
June 2026. The Microsoft UEFI CA 2023 is replacing it.

Debian's shim carries **both** signatures, so one image boots on firmware that
trusts either certificate:

| Firmware db contains | Result |
|---|---|
| 2011 CA only (most existing machines) | Boots, via the 2011 signature |
| Both, after the Windows Update rollout | Boots |
| 2023 CA only (hardware shipping from 2026) | Boots, via the 2023 signature |

You can check any built image yourself:

```sh
xorriso -osirrox on -indev zeroize-live-bookworm-amd64.iso \
        -extract /EFI/boot/bootx64.efi /tmp/bootx64.efi
sbverify --list /tmp/bootx64.efi | grep "CN="
```

You should see both `Microsoft Corporation UEFI CA 2011` and `Microsoft UEFI CA
2023`. The build runs this check itself and warns loudly if either signature is
missing. That matters, because a bootloader package that failed to install still
produces a bootable-*looking* ISO that a Secure Boot machine silently refuses.

The build passes `--uefi-secure-boot enable` rather than leaving live-build on
its `auto` default, so a missing signed bootloader fails the build instead of
the boot.

### If the Machine Refuses to Boot It

Almost always the same cause: **the firmware trusts the Windows CA but not the
third-party one.** Microsoft operates two separate Secure Boot CAs. Their names
are close enough to be actively misleading:

| Certificate in firmware setup | What it signs |
|---|---|
| **Windows** UEFI CA 2023 (was: Microsoft Windows Production PCA 2011) | Windows' own bootloader, and nothing else |
| **Microsoft** UEFI CA 2023 (was: Microsoft Corporation UEFI CA 2011) | Third-party bootloaders: Linux shim, so **this image** |
| Microsoft Option ROM UEFI CA 2023 | PCIe option ROMs: GPUs, RAID controllers |

Zeroize's shim is signed by the **third-party** CA, under both its 2011 and 2023
names. A machine with only the Windows CA enabled rejects it, and would equally
reject Ubuntu, Fedora, Clonezilla or any other Linux live medium. It isn't a
fault in the image.

Enabling the third-party CA is off by default on a growing number of OEM
machines, particularly HP business hardware and anything prepared for Device
Guard.

**On HP** (F10 at power-on, *Security* -> *Secure Boot Configuration*):

1. Tick **Microsoft UEFI CA 2023**.
2. Optionally also tick **Enable MS UEFI CA key**, the legacy 2011 third-party
   CA. The shim carries both signatures, so either one alone is sufficient.
3. Leave **Windows UEFI CA 2023** ticked, or the machine will not boot Windows.
4. F10 to save, then reboot and retry.

If those checkboxes won't toggle, set a **BIOS administrator password** first.
HP gates Secure Boot key management behind one. The warning about
*Sure Start Secure Boot Keys Protection* applies to the Import / Clear / Reset
options above the CA list, not to the CA checkboxes themselves.

Dell calls the same thing *Allow Microsoft UEFI CA* or *UEFI CA (3rd party)*
under Boot Configuration; Lenovo ships it as *Allow Microsoft 3rd Party UEFI
CA* under Security -> Secure Boot.

**If site policy forbids enabling it**, in order of preference:

1. **Turn Secure Boot off for the wipe.** The machine is being decommissioned
   and its drive is about to be destroyed.

   Turn it back on afterwards if the machine is being redeployed.
2. Wipe on a dedicated bench machine that permits the third-party CA.
3. Pull the drive and erase it from the bench machine. Note that USB-to-NVMe
   bridges rarely pass the NVMe admin command set through, so an enclosure
   usually leaves only the software overwrite methods available.

Enrolling your own key through MOK is **not** a workaround: MOK sits below shim
in the chain and can't authorise shim itself, which is what the firmware is
refusing.

Once it does boot, confirm the machine really was enforcing:

```sh
mokutil --sb-state      # "SecureBoot enabled"
```

### Caveats

- **This is Debian's shim, not a Zeroize-signed one.** Nothing here is signed by a
  key you control, so `mokutil` enrolment isn't required and isn't used.
- **Only the boot chain is verified, not the application.** Secure Boot attests
  that the kernel Debian shipped is the kernel that booted.

  Zeroize itself is a Python package on the live filesystem, covered by the
  squashfs and not by a signature. The ISO's SHA-256 is what attests to it.
- **Custom or locked-down firmware may still refuse it.** Machines with only an
  OEM key in db reject every Linux live image, this one included. So do machines
  with the Microsoft third-party CA removed by policy. `mokutil --sb-state` is
  installed in the live session to help you diagnose that.

## Where Certificates Go

The live filesystem is a tmpfs, and the boot medium is a read-only ISO 9660
image. Anything written to either is gone at power off, which won't do for the
one thing the tool exists to produce.

So Zeroize looks for a mounted, writable volume labelled **`ZEROIZE-OUT`** and
writes certificates to `Zeroize Certificates\` on it. That's either a second
partition on the boot stick or a separate stick. See [Adding a Certificates
Partition by Hand](#adding-a-certificates-partition-by-hand-not-recommended).

Resolution order, first match wins:

1. `certificate.output_directory`, if set in `/etc/zeroize/config.json`.
2. A mounted writable volume labelled `certificate.output_volume_label`
   (default `ZEROIZE-OUT`).
3. The invoking user's home directory, which in the live session is RAM.

The USB image carries that volume as its third partition, so in normal use it's
always there. If it's missing (booted from the `.iso`, or the partition is
damaged), certificates still get written, **just to RAM**. The result screen
always shows the full path, and there's a `READ ME FIRST.txt` in the live
session's certificates folder telling you to copy them off before shutting down.

### Baking in Site Configuration

Building a permanent appliance? Put the organisation block and any settings into
the image. Every certificate it produces is then correctly attributed, and nobody
has to remember.

First save the settings as `config.json`:

```json
{
  "organisation": {
    "name": "Contoso Asset Disposal",
    "department": "IT Operations",
    "contact_email": "itad@contoso.example"
  },
  "certificate": { "output_volume_label": "ZEROIZE-OUT" }
}
```

Then put the file into a work folder of your own and build there. Without
`WORK_DIR`, each build starts in a new, empty folder:

```bash
export WORK_DIR=/var/tmp/zeroize-iso
mkdir -p "$WORK_DIR/config/includes.chroot/etc/zeroize"
cp config.json "$WORK_DIR/config/includes.chroot/etc/zeroize/"
python3 build.py iso
```

If you build with `sudo`, pass the folder along: `sudo WORK_DIR="$WORK_DIR" ...`.
The build keeps a folder that you chose, so delete it before the next build.

Boot the image once and run `sudo zeroize config` to check the settings before
you rely on them.

Editing `/etc/zeroize/config.json` inside a running live session works, but
doesn't survive a reboot.

## The Boot Medium Protects Itself

Zeroize detects the live medium it booted from (mounted at `/run/live/medium`)
and refuses to list it as erasable. The check looks at what's mounted rather than
at device names, which matters here: the boot stick is often `/dev/sda` while the
drive to wipe is `/dev/nvme0n1`.

## Boot Parameters

The image boots with `boot=live components quiet splash noeject username=zeroize
hostname=zeroize`.

`noeject` is deliberate: a wipe appliance is routinely shut down with the USB
still in it, and the default prompt to remove the medium blocks unattended
teardown. `nomodeset` is deliberately *not* set, because it breaks the
compositor on most modern hardware and the desktop is the whole point.
