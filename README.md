# LG webOS Debloat

Reduce LG promotions and unnecessary app preloading on a rooted LG TV. Keep Plex, YouTube, TV inputs, Settings and Homebrew. Optionally install a simple replacement Home screen.

For basic steps EVERYONE can take use <https://cleanyour.tv/> - It has fantastic step by step features to remove off ANY AND ALL TVS!

No firmware flashing, app-directory deletion, or third-party in-stream ad blocking. Changes are limited to recognized capabilities and recorded for restore.

![Custom Home on the reference LG webOS TV](docs/screenshots/custom-home.png)

## 1. Requirements

Before starting, sign up for a free LG Developer Account: [https://webostv.developer.lge.com/](https://webostv.developer.lge.com/)

<img width="451" height="353" alt="image" src="https://github.com/user-attachments/assets/01f68b19-49f9-4cb7-ab48-1a80a066ac37" />

_Note: Click login then look for the signup link below the login button_

### Quick install requirements

Download this repository (Code > Download ZIP), extract it, and open a terminal
in that folder. Replace `tv` below with your TV's IP address or SSH alias.
If Git is already installed, you can clone it instead:

```sh
git clone https://github.com/ChrisTitusTech/lg-debloat.git
cd lg-debloat
```

**Windows** (Administrator PowerShell):

```powershell
powershell -ExecutionPolicy Bypass -File .\requirements.ps1 --host tv
```

**Linux:** Debian/Ubuntu, Fedora, Arch or openSUSE (sudo/root required):

```sh
sh requirements.sh --host tv
```

Both install Python 3.9+, Git, OpenSSH client, Node.js/npm and webOS CLI, then
launch the TV setup wizard. Windows requires winget (Microsoft App Installer).
On Linux x64/ARM64, an older distro Node gets a checksum-verified Node 24
installation under `~/.local/share/lg-debloat/node`; follow the printed PATH
command for later custom Home builds. Run `sh requirements.sh` as your normal
user; it requests sudo only for system packages.
Add `--custom-home` to check custom Home packaging tools. The Python wizard remains available
as `python3 requirements.py --host tv` for computers already set up.

For initial Developer Mode access, the wizard can run `ares-setup-device` and
`ares-novacom --device DEVICE --getkey`. Follow the prompts to configure
`prisoner` on port `9922`, enable Key Server in the TV app, and enter the TV
passphrase directly into the LG CLI. See [LG's setup instructions](https://webostv.developer.lge.com/develop/getting-started/developer-mode-app).
Already rooted TVs skip this step. The Developer Mode key does not grant
Homebrew root access. After rooting, enable SSH in Homebrew Settings. If the
root connection fails, choose `setup` in the wizard: it creates a separate key,
asks SSH to verify the TV host fingerprint and prompt for the initial password
(default `alpine`), then adds the public key without removing existing keys.
It verifies root access and prints the next command with the correct key path.
Choose `retry` after fixing TV/network settings or `quit` to stop. Keep the key
on your computer; never share its private file. `--check-only` on the Python wizard skips setup; the platform installers still install packages.

The wizard checks computer tools and trusted root SSH. If the TV is not rooted,
it opens the upstream [rooting guide](https://www.webosbrew.org/rooting/).
Check your exact model and firmware at [Can I Root My TV?](https://cani.rootmy.tv/).
Rooting and Homebrew installation may require TV/USB steps; webOS 2+ does not
guarantee compatibility. Developer Mode alone is insufficient.

You need Python 3.9+, Git, OpenSSH, and a rooted TV with Homebrew and
key-authenticated root SSH. [webOS CLI](https://webostv.developer.lge.com/develop/tools/cli-installation)
is included for Developer Mode key retrieval and custom Home. Use `--check-only` to skip prompts/browser
opening, or `--identity` / `--known-hosts` for explicit SSH files.

Replace `tv` in all commands with your TV's SSH alias or LAN address.
The debloat script always logs in as root; `--host root@TV_IP` also works. Verify the TV's host key before connecting.

```sh
ssh -o BatchMode=yes -o StrictHostKeyChecking=yes root@tv id
python3 lg-debloat.py --version
```

Use the key path printed by the wizard with `ssh -i KEY_PATH` and append
`--identity KEY_PATH` to every debloat command below. On Windows, replace
`python3` with `py -3`. The SSH command must report UID 0. For connection troubleshooting, see the [reference guide](docs/reference.md#access-and-backups).

## 2. Choose and preview your cleanup

```sh
python3 lg-debloat.py plan --host tv
```

The default profile hides installed advertising, Brand Shop and demo tiles, disables supported promotion/ACR settings, and adjusts selected preload policies. It does not lock or uninstall apps. Unsupported settings are skipped.

For a leaner setup with more built-in tiles hidden:

```sh
python3 lg-debloat.py plan --host tv --profile minimal
python3 lg-debloat.py apply --host tv --profile minimal --dry-run
```

### Optional: custom Home

For a launcher with YouTube, Plex, HDMI 1-3, Live TV, AV and Component, install the current LG CLI and preview the combined cleanup:

```sh
npm install -g @webos-tools/cli
python3 tools/download-backgrounds.py
python3 lg-debloat.py plan --host tv --profile minimal --custom-home
```

The background download is optional: Home works with a dark fallback. The seven checksum-pinned public-domain photos rotate daily and are bundled offline. Short-press Home opens the custom launcher; hold Home for at least 1.5 seconds to open LG Home. The existing LG Home stays installed.

The script refuses an unfamiliar key-filter chain or an existing custom Home installation. These input IDs and the long-press fallback are model-dependent.

## 3. Apply

Review the plan, then apply using the **same options**. For the default profile:

```sh
python3 lg-debloat.py apply --host tv
```

If you planned the minimal/custom Home setup, append `--profile minimal` or `--profile minimal --custom-home` respectively to the apply command.

Keep `private/universal-state.json`: the script records original values before changing anything and verifies each write. The journal is private, tied to the TV's verified SSH host key, and never overwritten by a new apply.

## 4. Verify and undo

```sh
python3 lg-debloat.py status --host tv
```

Test Plex, YouTube, Settings, the inputs you use and both Home-button actions (if custom Home was installed). Reboot when ready, then run status again. Some preload policies are runtime-only and may reset on reboot.

If `status` then reports `DRIFT` for values the TV put back, restore them from the journal without planning again:

```sh
python3 lg-debloat.py reapply --host tv
```

On some TVs the app block list and the preload policies reset on every reboot. To have them restored automatically after each boot, install the start-up hook that the script generates from the journal:

```sh
python3 lg-debloat.py hook --host tv
```

The hook needs Homebrew. It is recorded in the journal, listed by `status`, and removed by `restore` before the values it protects. Removing it also stops a copy that is still running from the last boot; if that fails, `restore` leaves the values the hook protects unchanged and reports it. On the TV, `/tmp/lg-debloat-hook.log` shows what it did after the last boot.

To preview and restore the original state:

```sh
python3 lg-debloat.py restore --host tv --dry-run
python3 lg-debloat.py restore --host tv
python3 lg-debloat.py status --host tv
```

The journal is retained after restore. Use a new `--state` path for a later apply; do not delete your only recovery record. If a write or restore fails, keep the journal, resolve the error and retry restore.

## Other options

| Option | Purpose |
| --- | --- |
| `--dry-run` | Preview apply or restore without changes. |
| `--keep APP_ID` | Preserve the selected app's visibility/preload policy; repeat as needed. |
| `--state private/other-tv.json` | Separate journals for different TVs or runs; use the same path for status/restore. |
| `--identity PATH`, `--known-hosts PATH` | Use explicit SSH key and trusted-host files. |
| `--region REGION_NAME` | Choose a verified existing regional block-list file when discovery finds several. |
| `--disable-auto-power-sync` | Disable HDMI-linked power control (all HDMI devices), without changing SIMPLINK. |
| `--block-updates` | Optional Homebrew update-host blocking on reboot; if requested, verified last. Also prevents normal firmware security fixes. |
| `reapply` | Put back journaled values the TV reset after a reboot; the recorded originals are kept. |
| `hook`, `hook --remove` | Install or remove a Homebrew start-up hook that restores reset values after each boot. |

```sh
python3 lg-debloat.py --help
```

The [standalone v0.1 release](https://github.com/ChrisTitusTech/lg-debloat/releases/tag/v0.1) supports cleanup without custom Home. The [v0.2 release](https://github.com/ChrisTitusTech/lg-debloat/releases/tag/v0.2) includes the setup installers and optional custom Home; use its full source archive for setup.

## Testing and reference

```sh
sh tools/check.sh
```

The checks use local fixtures, and also build a Home IPK if `ares-package` is available. See the [development requirements](docs/reference.md#development-and-privacy).

Validated on a 2019-era webOS 4.x TV. Some changes reset after reboot;
full live restore and fresh custom Home installation remain unverified.
On a 2020 webOS 5.6.2 TV (firmware 04.64.00), `reapply`, `hook` and a live
restore of the default profile without custom Home were exercised; the block
list and the browser preload policy reset on reboot.
No measured speedup or universal compatibility is claimed.

See the single [reference guide](docs/reference.md) for manual firmware-specific overlays, AirPlay/optional apps, updates, backups, build steps, recovery and observed results.

[MIT license](LICENSE) | [Photo credits and licensing](NOTICE)
