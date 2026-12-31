# Erasing Drives

Erasing a drive only takes a few clicks. Making sure it's the **right** drive is the part that deserves your time, so that's where this page starts.

After that it's the daily job: pick a method, erase and keep the record.

## Before You Erase

> [!CAUTION]
> **Erasing destroys every partition and every file on the drive, permanently.** Nobody can get the data back, Zeroize included. Copy off anything you need first.

- **Match the serial number to the label on the physical drive.** Names such as `/dev/sdb` can point to a different drive after a restart or a rescan.
- **Unplug drives you want to keep,** where you can. A drive that isn't connected can't be erased by mistake.
- **Don't count on a drive being blocked for you.** Zeroize only protects the drives this running system is using.

## What Is Protected

Zeroize blocks a drive when it finds one of these on it:

- A mounted system path: `/`, `/boot`, `/boot/efi`, `/efi`, `/usr`, `/var`, `/etc` or `/home`.
- The live medium Zeroize booted from.
- Active swap.

Read-only devices can't be erased either. You can see a protected drive in the list, but you can't select it, and no setting turns that off.

The check goes by what's actually mounted, not by device names. On a live USB the stick is often `/dev/sda` while the drive to erase is `/dev/nvme0n1`, so a guess by name would get it backwards.

> [!WARNING]
> **Everything else is fair game.** A drive holding another operating system, backups, or part of a RAID or storage pool that isn't mounted right now can be selected and erased. The check looks at mount points and swap, not at what the data is. On unusual storage layouts, ZFS for example, don't count on the system drive being detected. Check the list yourself.

A drive with mounted filesystems that aren't system paths is refused when the run starts, unless the setting `safety.allow_mounted_devices` is on. With it on, Zeroize unmounts them and **erases the drive**.

## Erase in the Window

1. **Review the drive list.** Each drive shows its model, serial number, size and partitions. Press the rescan button after you plug in or unplug anything.
2. **Select the drives.** **Select all erasable** ticks every drive that isn't protected, so read the list again after using it. Pressing it again clears them.
3. **Pick a method for each drive,** or keep the recommended one. The information button on a drive shows every method and why some are unavailable. [Erase Methods](erase-methods.md) explains the choice.
4. **Press Erase.** The button says how many drives you picked. The dialog lists each drive's path, product, serial number, size and method. **This is the last chance to stop.**
5. **Enter your name.** It's printed on the certificate. Account names such as `root` or `user` aren't accepted, and the box is never filled in for you.
6. **Type `ERASE`** and press the **Erase** button.
7. **Open the certificate** when the run finishes, and check the result of every drive. The result screen has **Open certificate** and **Open certificate folder** buttons.

The settings can change the word to type, or turn off the typed word or the name. See [Command Line and Settings](command-line.md#settings).

The command line has no dialog. It asks for no typed word and doesn't check the name. See [erasing from the command line](command-line.md#erase-from-the-command-line).

## During a Run

Several drives are erased at once, four by default. Keep the power on and leave the drives connected until every drive is done.

**Stop what can be stopped has limits.** A drive still waiting for its turn isn't started. A software overwrite stops between blocks and leaves a drive that is only partly erased. Sanitize, Format, Secure Erase and TRIM can't be stopped once started, so stopping does **not** cancel them.

> [!IMPORTANT]
> An ATA Secure Erase that is interrupted, for example by a power cut, can leave the drive locked with a password. See [unlocking it](troubleshooting.md#a-drive-is-locked-after-an-interrupted-erase).

## Checks at the Start of Each Drive

Just before a drive is erased, Zeroize reads the serial number at that path again. If it no longer matches the drive you picked, that drive is not erased. A drive that reports no serial number is erased with a warning in the log, so take extra care with those.

It also refuses a drive that is marked as the system drive or read-only, a method the drive doesn't support, and mounted filesystems unless the settings allow unmounting. These go by the last scan, so rescan after you plug in, mount or unmount anything.

A drive that fails a check is not erased, and the report says why.

Two more safeguards sit underneath:

- **The kernel** refuses an exclusive open of a mounted device, which stops a software overwrite whatever the checks above decided.
- **Every command is logged before it runs**, with all its arguments, to `/var/log/zeroize/` in CMTrace format, one timestamped file per run.

## After a Run

A **Certificate** file means every drive in the run succeeded. A **Report** file means at least one didn't. Read it, and don't treat that drive as erased. See [Certificates](certificates.md).
