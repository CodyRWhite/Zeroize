# Building and Development

Want your own package or live image, or a change to the code? This page covers both. To only use Zeroize, [download it](getting-started.md#choose-a-download) instead.

> [!CAUTION]
> Zeroize erases drives. Before you run a change of your own, read [where it's safe to run it](https://github.com/CodyRWhite/Zeroize/blob/main/CONTRIBUTING.md#before-you-run-anything).

## Build Targets

```sh
python3 build.py stage   # assemble the install tree under build/stage
python3 build.py deb     # needs dpkg-deb  (Debian/Ubuntu host)
python3 build.py rpm     # needs rpmbuild  (Fedora/RHEL/openSUSE host)
python3 build.py iso     # needs live-build (Debian/Ubuntu host, root)
python3 build.py all     # deb + rpm
python3 build.py clean   # remove the build folder
```

Everything lands in `build/`, and the finished files in `build/dist/`.

`stage` works anywhere, including Windows, so you can inspect the tree without a Linux host. The ISO builds under **WSL2** (not WSL1) as long as the scratch tree stays on the Linux filesystem rather than `/mnt/c`. The [live image guide](../packaging/iso/README.md#building) explains.

## Build in a Container

```sh
docker run --rm -v "$PWD":/src -w /src debian:12 \
  sh -c 'apt-get update && apt-get install -y dpkg-dev python3 && python3 build.py deb'

docker run --rm -v "$PWD":/src -w /src fedora:40 \
  sh -c 'dnf install -y rpm-build python3 && python3 build.py rpm'
```

## What a Package Installs

A plain package tree at `/usr/lib/zeroize` with a launcher at `/usr/bin/zeroize`, rather than a Python site-packages directory. Those directories differ across distributions and, on Fedora and RHEL, carry the Python minor version. The `.deb` and the `.rpm` install the same tree.

Dependencies come from the distribution's archive, and nothing is bundled.

The logo and every icon are generated at build time from [`zeroize/branding.py`](../zeroize/branding.py), so the mark has one definition.

## Development

```sh
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt

python -m pytest                          # no hardware needed
python -m ruff check .
python tools/make_sample_certificate.py   # render a sample for layout review
python -m zeroize --simulate              # the window, against made-up drives
```

`--simulate` covers the awkward combinations on purpose: Format NVM without Sanitize, Sanitize without Format, neither, a BIOS-frozen SATA disk, a spinning disk and a protected system disk.

[Architecture notes](OVERVIEW.md) explain how the pieces fit, and the [file index](INDEX.md) says what each file is for.
