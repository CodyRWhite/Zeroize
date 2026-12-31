## What and Why

<!-- What changes, and what is it for? -->

## What a Real Drive Would See

<!-- Which commands or writes reach a drive that didn't before, or no longer do? If there is no difference, say so. -->

## How It Was Checked

<!-- What did you run, and where: container, virtual machine or spare hardware? "Not tried on real hardware" is fine, if you say so. -->

<!-- Tick each line. If one doesn't fit, leave it open and write the reason after it: (n/a: only the docs change) -->

- [ ] Tests and `ruff check .` pass, and changed behaviour has a test
- [ ] `--dry-run` and `--simulate` still change nothing
- [ ] It ran only in a container, a virtual machine or on drives that can be lost
- [ ] README and docs still fit
- [ ] No serial numbers, certificates, logs or machine names are in the change or in this text
