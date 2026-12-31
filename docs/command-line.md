# Command Line and Settings

Prefer a terminal, or want to put an erase in a script? The command line does the same job as the window, with fewer questions asked. That makes it handy, and also easy to get wrong.

## Commands

```sh
sudo zeroize                                # open the window
sudo zeroize list                           # drives, and the methods each one supports
sudo zeroize config                         # the settings in force
sudo zeroize diagnostics                    # collect logs and drive details
sudo zeroize unfreeze --device /dev/sda     # clear an ATA security freeze
zeroize --version                           # print the version
```

`list` may detach and re-attach frozen SATA drives, as the window does on its first scan. A drive can come back under another name, so read the list again before you use a path.

`diagnostics` accepts `--output` with a folder. `unfreeze` suspends the machine only if you add `--suspend`, and then it goes straight to the suspend.

The options `--simulate`, `--dry-run`, `--verbose`, `--console` and `--quiet` go **before** the command name.

## Erase From the Command Line

> [!CAUTION]
> This starts erasing at once. There is no list to review, no word to type and no check of the operator name. `--yes-i-am-sure` is the only confirmation, so check every `--device` against its serial number with `sudo zeroize list` first. **The data can't be recovered.**

```sh
sudo zeroize erase --device /dev/nvme0n1 --device /dev/nvme1n1 \
                   --method nvme-sanitize-block \
                   --operator "Operator Name" \
                   --yes-i-am-sure
```

One `--method` applies to every `--device`. The keys are in [Erase Methods](erase-methods.md#all-methods). Add `--certificate-dir` to choose where the certificate goes.

| Exit code | Meaning |
|---|---|
| `0` | Every drive succeeded |
| `1` | A drive failed, or the certificate couldn't be written |
| `2` | Missing `--yes-i-am-sure`, an unknown or unsupported device or method, or a mistake in the options |
| `13` | Not run as root |

## Test Modes

Two options run Zeroize without erasing anything.

| | `--simulate` | `--dry-run` |
|---|---|---|
| Drives shown | A fixed set of made-up drives | Your real ones |
| Reads from real drives | No | Yes, with a fixed list of read-only commands |
| Erases, unmounts, unfreezes or suspends | No | No |
| Writes a certificate | No | No |
| Needs root | No | Yes |

```sh
zeroize --simulate          # made-up drives
sudo zeroize --dry-run      # real drives, nothing changed
```

A banner in the window names the mode. An erase goes through the steps and ends with **No drive was erased**. A command that isn't on the read-only list is held back, and the log says so.

A dry run can't answer everything. SAS sanitize methods show as unavailable, and it can't tell whether an NVMe controller would refuse Sanitize, because those checks are held back too.

## Settings

Zeroize reads `/etc/zeroize/config.json`, then `~/.config/zeroize/config.json` of the person who started it, which wins. Sections are merged, so a file needs only the keys it changes. Unknown keys are ignored. A file that isn't valid JSON is ignored as a whole, so check with `sudo zeroize config`.

### `organisation`

| Key | Default | Meaning |
|---|---|---|
| `name` | empty | Printed on the certificate |
| `department` | empty | Printed on the certificate |
| `address_lines` | empty list | Printed on the certificate, one line each |
| `contact_email` | empty | Printed on the certificate |
| `contact_phone` | empty | Printed on the certificate |
| `customer` | empty | Printed on the certificate |
| `reference` | empty | Printed on the certificate |
| `operator` | empty | Used by the command line without `--operator`, and by the window when names are not required |

### `certificate`

| Key and default | Meaning |
|---|---|
| `output_directory`<br>default empty | Forces where certificates go |
| `output_volume_label`<br>default `ZEROIZE-OUT` | Volume to save to |
| `include_command_log`<br>default `true` | Append the commands run |
| `include_prior_layout`<br>default `true` | Show the old partition layout |
| `write_json_sidecar`<br>default `true` | Write the `.json` file |
| `copy_log_beside_certificate`<br>default `true` | Copy the log beside the PDF |
| `max_serials_in_filename`<br>default `4` | Serial numbers in the name, at least 1 |

### `erase`

| Key and default | Meaning |
|---|---|
| `verification_percent`<br>default `10.0` | Share of the drive sampled, 0 to 100. `0` turns verification off |
| `max_concurrent_jobs`<br>default `4` | Drives erased at once, 1 to 32 |
| `overwrite_block_size`<br>default `4194304` | Bytes per write, 65536 to 67108864 |

### `safety`

| Key and default | Meaning |
|---|---|
| `require_typed_confirmation`<br>default `true` | The window asks for a typed word |
| `confirmation_phrase`<br>default `ERASE` | The word |
| `allow_mounted_devices`<br>default `false` | Unmount and erase instead of refusing |
| `require_operator_name`<br>default `true` | The window asks for a name |
| `auto_unfreeze_on_scan`<br>default `true` | Detach and re-attach frozen drives on the first scan |

The protection of the system drive has no setting.
