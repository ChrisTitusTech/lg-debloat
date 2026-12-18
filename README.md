# LG webOS Debloat

Reduce LG promotions, ads, and unnecessary app preloading on a rooted LG webOS TV while keeping Plex, YouTube, TV inputs, Settings, and Homebrew intact. For a replacement Home screen, use **[Luma](https://github.com/ecklf/lg-luma)**.

For basic steps EVERYONE can take use <https://cleanyour.tv/> - It has fantastic step by step features to remove off ANY AND ALL TVS!

Changes are capability-checked and recorded in a local recovery journal so you can verify or restore them at any time. No firmware flashing or app-directory deletion.

## 1. Requirements

You need a rooted LG TV with [Homebrew Channel](https://github.com/webosbrew/webos-homebrew-channel) and key-authenticated root SSH. Check your TV's compatibility at [Can I Root My TV?](https://cani.rootmy.tv/) and follow the [webOS rooting guide](https://www.webosbrew.org/rooting/) (which may require a free [LG Developer Account](https://webostv.developer.lge.com/)).

Clone or download this repository, then run the setup script from its folder (replace `tv` with your TV's IP or SSH alias):

```sh
git clone https://github.com/ChrisTitusTech/lg-debloat.git
cd lg-debloat
```

**Windows** (Administrator PowerShell, requires winget):

```powershell
powershell -ExecutionPolicy Bypass -File .\requirements.ps1 --host tv
```

**Linux** (Debian/Ubuntu, Fedora, Arch, openSUSE — run as your normal user):

```sh
sh requirements.sh --host tv
```

The installer sets up Python 3.9+, Git, OpenSSH, Node.js, and the LG webOS CLI, then runs `requirements.py` to guide Developer Mode key retrieval (if needed) and root SSH key setup. Confirm root access before continuing:

```sh
ssh -o BatchMode=yes -o StrictHostKeyChecking=yes root@tv id
```

It must report `uid=0`. If the wizard created a dedicated key, pass `--identity KEY_PATH` to the commands below. On Windows, use `py -3` instead of `python3`.

## 2. Preview and apply cleanup

Preview the default profile (hides ad/Brand Shop/demo tiles, disables supported promotion/ACR settings, and adjusts preload policies):

```sh
python3 lg-debloat.py plan --host tv
```

Or use `--profile minimal` to hide additional built-in tiles:

```sh
python3 lg-debloat.py plan --host tv --profile minimal
python3 lg-debloat.py apply --host tv --profile minimal --dry-run
```

Apply using the same options you reviewed:

```sh
python3 lg-debloat.py apply --host tv
```

Keep `private/universal-state.json` — it stores original values for restore and is tied to your TV's SSH host key.

## 3. Replacement Home screen (Luma)

This project recommends **[Luma](https://github.com/ecklf/lg-luma)** with **[Home Chooser](https://github.com/webosbrew/home-chooser)** instead of a custom launcher:

1. Open **Homebrew Channel** on the TV and install **Luma** and **Home Chooser** from the default apps repository.
2. Open **Home Chooser** once to finish its root setup.
3. Open **Home Chooser** again, select **Luma**, and confirm.
4. Press **Home** to launch Luma. (Luma recommends enabling **Quick Start+** if available.)

See the [Luma repository](https://github.com/ecklf/lg-luma) for screenshots, compatibility, and SSH installation instructions.

## 4. Verify and restore

```sh
python3 lg-debloat.py status --host tv
```

Reboot and run `status` again — some preload policies are runtime-only and may reset on reboot.

If `status` then reports `DRIFT` for values the TV put back, restore them from the journal without planning again:

```sh
python3 lg-debloat.py reapply --host tv
```

On some TVs the app block list and the preload policies reset on every reboot. To have them restored automatically after each boot, install the start-up hook that the script generates from the journal:

```sh
python3 lg-debloat.py hook --host tv
```

The hook needs Homebrew. It includes only file and preload entries already marked `applied`; rerun `hook` after using `reapply` to finish any pending entries. It is recorded in the journal, listed by `status`, and removed by `restore` before the values it protects. Removing it also stops a copy that is still running from the last boot; if that fails, `restore` leaves the values the hook protects unchanged and reports it. On the TV, `/tmp/lg-debloat-hook.log` shows what it did after the last boot.

To preview or undo recorded changes:

```sh
python3 lg-debloat.py restore --host tv --dry-run
python3 lg-debloat.py restore --host tv
```

## Options

| Option | Purpose |
| --- | --- |
| `--profile conservative\|minimal` | Cleanup scope (default: `conservative`). |
| `--dry-run` | Preview `apply`, `restore`, `reapply`, or `hook` without writing changes. |
| `--keep APP_ID` | Preserve an app's visibility/preload policy (repeatable). |
| `--state PATH` | Custom journal path for separate TVs or runs. |
| `--identity PATH`, `--known-hosts PATH` | Explicit SSH key and trusted-host files. |
| `--region NAME` | Select a specific regional block-list file when multiple exist. |
| `--disable-auto-power-sync` | Disable HDMI-linked power control without changing SIMPLINK. |
| `--block-updates` | Enable Homebrew update-host blocking on reboot (blocks security updates too). |
| `reapply` | Put back journaled values the TV reset after a reboot; the recorded originals are kept. |
| `hook`, `hook --remove` | Install or remove a Homebrew start-up hook that restores reset values after each boot. |

## Testing and reference

```sh
sh tools/check.sh
```

See [docs/reference.md](docs/reference.md) for manual firmware-specific overlays, AirPlay/optional apps, backups, and recovery details.

[MIT license](LICENSE) | [Third-party notices](NOTICE)
