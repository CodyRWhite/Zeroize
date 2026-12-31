# Security

Please don't open an issue or a pull request for a security problem.
[Report it in private](https://github.com/CodyRWhite/Zeroize/security/advisories/new)
on GitHub instead.

## What to Send

- What happens, and what you expected.
- How to repeat it, preferably in a virtual machine or on a drive you can lose.
- The version or commit, how you installed it (`.deb`, `.rpm`, live image or
  source) and your distribution.
- The drive type and transport (NVMe, SATA, SCSI, USB), if it matters.

Remove serial numbers, host names and anything else that identifies you or a
customer. Certificates, logs and diagnostics exports are full of them.

## What Counts

Zeroize runs as root, destroys data and then vouches for it. These are all
security problems:

- **The wrong target:** a drive you didn't select gets changed or erased, or the
  protection of the running system or the live medium can be bypassed.
- **A false result:** an erase or its verification is reported as successful
  when the data is still there.
- **A misleading certificate:** wrong drive, serial number, method or outcome,
  or content from a drive or a file that can forge any of them.
- **More rights than intended:** a way to use Zeroize, its launcher, its polkit
  policy or the live image to run something as root.
- **Leaked information:** a certificate, log or diagnostics export holds secrets
  it has no reason to hold.
- **Tampered downloads:** a problem in how releases and images are built,
  checksummed or published.

Not sure whether it counts? Report it in private anyway.

The [known limitations](README.md#known-limitations) describe what Zeroize
can't do. A way around what they promise still counts.

## Supported Versions

Fixes land on `main` and ship in the next release. Only the
[newest release](https://github.com/CodyRWhite/Zeroize/releases/latest) is
supported, and older ones get no backports.

This is a spare-time project, so an answer can take a few days.
