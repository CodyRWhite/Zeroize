# Contributing

Bug reports, ideas and fixes are welcome. Start in the
[issues](https://github.com/CodyRWhite/Zeroize/issues). Security problems go
[in private](SECURITY.md) instead.

## Before You Run Anything

> [!CAUTION]
> Zeroize erases drives, and there is **no undo**. Do **not** try your changes on
> a computer whose drives hold anything you want to keep.

Run it only in one of these:

- **A container** started without `--privileged`, without `--device` and without
  `/dev`, `/sys` or `/run` mounted from the host.
- **A virtual machine** with no physical disk or USB drive passed through.
- **A spare machine** where you can afford to lose every drive that's attached.

That goes for every option and for the scripts in `tools/` as well. A change you're
still working on can break any safeguard, so the place you run it has to be the
safety net.

## Run the Checks

You need Python 3.11 or newer. CI tests on 3.11, 3.12 and 3.13, and 3.11 is the
floor because Debian 12 ships it.

This runs the tests and the linter in a throwaway container. It streams in a
copy of your checkout, so nothing on your computer is mounted. Run it from the
top of the repository:

```sh
tar -c --exclude=.git --exclude=.venv --exclude=build . |
  podman run --rm -i docker.io/library/python:3.11-slim sh -c '
    mkdir /work && cd /work && tar -x &&
    pip install -r requirements-dev.txt &&
    python -m pytest && ruff check .'
```

Docker works too: swap `podman` for `docker`. The tests need no drives and no
GTK, and they should stay that way.

CI also does these:

- **Shell syntax:** `bash -n` on `packaging/iso/build-iso.sh`, the image hooks
  and `tools/*.sh`.
- **Line endings:** shell scripts, Python files, hooks and the launcher must use
  LF, never CRLF.
- **Packages:** `python3 build.py deb` and `python3 build.py rpm`. The
  [build notes](README.md#building) say what each one needs.

`tools/check-local.sh` runs the lint, test and syntax checks in a Debian 12
chroot. It needs root and a chroot made by `tools/build-iso-chroot.sh`, so use
it only in a virtual machine. A chroot is not a sandbox.

## Make a Change

1. **Branch** for one topic, such as `feature/short-name`.
2. **Add a test** for behaviour you change, under `tests/`.
3. **Update the docs** that describe it.
4. **Open a pull request** into `main`. Say what changes, why, and how you tried
   it. "Not tried on real hardware" is a fine answer, as long as you say so.

Commit and pull request titles are plain sentences that say what changes.

**The templates are checked.** Issues and pull requests need text under each
heading. Tick each line of the checklist, or write `(n/a: reason)` after it. A
comment says what is still missing, and an edit runs the check again. An
incomplete issue closes after 14 days without an answer.

## Keep Private Things Out

Certificates, logs and diagnostics exports carry serial numbers and details of
the machine. Don't commit them, and black those details out before you attach
anything to an issue or a pull request.
