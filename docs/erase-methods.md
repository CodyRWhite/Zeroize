# Erase Methods

Not sure which method to pick? You usually don't have to. Zeroize reads what each drive says it supports, offers only those methods and preselects one for you.

Where a drive has its own erase command, that's the best tool for the job. If a method you expected isn't offered, the information button on the drive, or `zeroize list`, shows the reason.

> [!CAUTION]
> Every method on this page destroys the data on the drive. None of them can be undone.

## Which One Is Recommended

Zeroize preselects the first method in this order that the drive supports:

1. NVMe Sanitize, crypto erase, then block erase.
2. NVMe Format, cryptographic erase, then user data erase.
3. SCSI Sanitize, crypto, then block.
4. ATA Sanitize, crypto scramble, then block erase.
5. ATA Enhanced Secure Erase, then ATA Secure Erase.
6. A software overwrite, DoD 3-pass.

TRIM and NVMe Sanitize overwrite are never preselected. Software overwrites are offered on any writable drive, including drives that have better choices.

## All Methods

| Method | Key | Standard on the certificate |
|---|---|---|
| NVMe Sanitize, crypto erase | `nvme-sanitize-crypto` | NIST SP 800-88r1 Purge |
| NVMe Sanitize, block erase | `nvme-sanitize-block` | NIST SP 800-88r1 Purge |
| NVMe Sanitize, overwrite | `nvme-sanitize-overwrite` | NIST SP 800-88r1 Purge |
| NVMe Format, cryptographic erase | `nvme-format-crypto` | NIST SP 800-88r1 Purge |
| NVMe Format, user data erase | `nvme-format-user-data` | NIST SP 800-88r1 Purge |
| SCSI Sanitize, crypto | `scsi-sanitize-crypto` | NIST SP 800-88r1 Purge |
| SCSI Sanitize, block | `scsi-sanitize-block` | NIST SP 800-88r1 Purge |
| ATA Sanitize, crypto scramble | `ata-sanitize-crypto` | NIST SP 800-88r1 Purge |
| ATA Sanitize, block erase | `ata-sanitize-block` | NIST SP 800-88r1 Purge |
| ATA Enhanced Secure Erase | `ata-secure-erase-enhanced` | NIST SP 800-88r1 Purge |
| ATA Secure Erase | `ata-secure-erase` | NIST SP 800-88r1 Purge |
| Whole-device TRIM | `discard-trim` | Vendor TRIM - outside NIST SP 800-88 |
| Overwrite, 1 pass zeros | `overwrite-zero` | NIST SP 800-88r1 Clear |
| Overwrite, 1 pass pseudorandom | `overwrite-random` | NIST SP 800-88r1 Clear |
| Overwrite, DoD 5220.22-M, 3 passes | `overwrite-dod-3` | US DoD 5220.22-M |
| Overwrite, DoD 5220.22-M ECE, 7 passes | `overwrite-dod-7` | US DoD 5220.22-M ECE |
| Overwrite, HMG IS5 Enhanced, 3 passes | `overwrite-hmg-3` | HMG Infosec Standard 5 Enhanced |
| Overwrite, German VSITR, 7 passes | `overwrite-vsitr-7` | BSI VS-ITR |
| Overwrite, Gutmann, 35 passes | `overwrite-gutmann-35` | Gutmann |

Whether a standard is good enough is up to your own policy.

## Limits Worth Knowing

### Crypto Erase

A crypto erase throws away the drive's encryption key. It protects only data that the drive actually encrypted, so you're trusting the maker's implementation.

### Overwriting Flash

SSDs and NVMe drives keep spare areas that a software overwrite **can't reach**. Some data can survive, however many passes you run. Use the drive's own erase command where it has one.

### TRIM

TRIM asks the drive to discard everything. It's offered only when the drive promises to read back zeros afterwards, and it isn't a NIST or DoD method.

### NVMe Drives With Several Namespaces

Sanitize covers the whole controller, so **every namespace on it is erased**, not only the one you picked. Format works on namespaces, so Zeroize formats each one in turn and lists them on the certificate.

## Verification

A software overwrite reads back sampled blocks after its last pass and compares them with what was written.

After a firmware method, Zeroize samples the drive, including its start and end, and looks for signs of partition tables, filesystems, encrypted volumes and swap. Finding one fails the drive. If the drive can't be opened again, the certificate says that verification was not performed.

By default 10% of the drive is sampled. On large drives a fixed limit applies, about 4 GB after a firmware method and about 80 GB after an overwrite with the default block size. A setting of `100` reads the whole drive back after an overwrite.

Sampling is a spot check, not proof that every block is gone. Setting `erase.verification_percent` to `0` **turns verification off**, after overwrites too.

## Time

A crypto erase is usually quick. A block erase or Secure Erase can take much longer, and overwriting a large spinning disk takes hours for each pass.

Zeroize doesn't wait forever. A drive is reported as failed when it passes one of these limits, although it may carry on by itself:

| Method | Limit |
|---|---|
| ATA Sanitize | Still running after 15 minutes |
| NVMe Sanitize | No progress for 15 minutes |
| NVMe Format | 6 hours |
| ATA Secure Erase | Three times the drive's own estimate, at least 30 minutes and at most 24 hours |
