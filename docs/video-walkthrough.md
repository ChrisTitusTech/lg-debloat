# LG webOS Debloat: video walkthrough

Recording outline and screenshot gallery for the [v0.2 workflow](../README.md).
All 12 repository screenshots are included here, including those removed from
README to keep the quick start concise.

TV screenshots are actual 1920 x 1080 captures of the reference webOS 4.x TV.
Terminal screenshots replay real output from that TV, replacing its address
with `tv` and omitting private SSH paths. These captures predate the v0.2 setup
wizard; record that wizard separately when demonstrating initial setup.

## 1. Open with the finished TV interface

Show the custom Home screen with YouTube, Plex and TV inputs.
Explain that this launcher is optional and the original LG Home remains available.
This is an existing reference installation, not evidence of a fresh install.

![Custom Home on the reference LG TV](screenshots/custom-home.png)

## 2. Developer account and computer setup

Start with a free [LG Developer Account](https://webostv.developer.lge.com/).
Click Login, then the signup link below the login button.

<img width="451" height="353" alt="LG developer login screen with signup link" src="https://github.com/user-attachments/assets/01f68b19-49f9-4cb7-ab48-1a80a066ac37" />

Download and extract the complete release ZIP, then open a terminal in its folder.
Replace `tv` with the TV's IP address or SSH alias.

Windows, in Administrator PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File .\requirements.ps1 --host tv
```

Linux, as your normal user (the installer requests sudo when needed):

```sh
sh requirements.sh --host tv
```

Record the wizard installing computer dependencies and, when needed, running
Developer Mode device setup and key retrieval. Explain the connection change:
Developer Mode uses `prisoner` on port `9922`; Homebrew uses `root` on port `22`
with a separate key. Developer Mode alone cannot run debloat.

Use the [upstream rooting guide](https://www.webosbrew.org/rooting/) and
[model/firmware checker](https://cani.rootmy.tv/) for the actual TV. The wizard
opens the guide when needed; it does not automatically root every LG TV.
Do not show passwords, TV passphrases, private keys or private recovery journals
in the recording.

## 3. Show Homebrew and confirm root access

Show the Homebrew catalog, then Settings: root status should be OK and SSH enabled.
The wizard can provision a separate root SSH key and verify UID 0.
The reference TV already had update blocking enabled; that is optional.

![Homebrew Channel catalog](screenshots/homebrew-channel.png)

![Homebrew Settings with root status OK and SSH enabled](screenshots/homebrew-settings.png)

For all commands below, append the `--identity KEY_PATH` printed by the wizard
when a dedicated key is used, and retain any `--known-hosts` option. On Windows,
use `py -3` instead of `python3`. Follow any PATH instruction printed by the installer.

## 4. Show the LG promotion settings

Show General > Additional Settings, then Home Settings > Home Promotion.
Menu labels vary by model and firmware. Describe supported changes as disabling
promotions and selected preloads, not removing streaming-service advertisements.

![Additional Settings: Quick Start Plus, Live Plus and Screen Saver Promotion off](screenshots/lg-additional-settings.png)

![Home Settings: Home Promotion off](screenshots/lg-home-promotion.png)

## 5. Preview the cleanup

```sh
python3 lg-debloat.py plan --host tv --profile minimal
python3 lg-debloat.py apply --host tv --profile minimal --dry-run
```

Point out each proposed change and any skipped settings. On the already-debloated
reference TV, four supported changes remained; plan and apply dry-run agreed.
Viewers should expect their own operation count to differ.

![Minimal plan with four remaining operations](screenshots/cli-plan.png)

For an optional custom Home install, use the complete repository and the same
`--custom-home` option for both plan and apply:

```sh
python3 tools/download-backgrounds.py
python3 lg-debloat.py plan --host tv --profile minimal --custom-home
```

The background download is optional; Home has a dark fallback. Fresh custom
Home installation remains unverified on live hardware.

## 6. Apply the reviewed plan

```sh
python3 lg-debloat.py apply --host tv --profile minimal
```

Use the same options as the reviewed plan. The example below applied four
operations with a separate recovery journal and left an existing custom Home
installation in place. Keep `private/universal-state.json` (or the chosen
`--state` file); it contains the original values needed to restore.

![Successful apply and private recovery journal](screenshots/cli-apply.png)

## 7. Demonstrate Home and HDMI navigation

Show a short Home-button press opening custom Home, then hold Home for at least
1.5 seconds to show the original LG launcher. These actions are model-dependent.
This original-launcher capture is after cleanup, not a before-debloat comparison.

![Original LG Home ribbon over custom Home](screenshots/lg-home-ribbon.png)

Select HDMI 1, press OK, and press Home to return. The reference TV had no active
HDMI source connected, so the input screen shows No Signal.

![HDMI 1 selected in custom Home](screenshots/hdmi-selected.png)

![HDMI 1 input showing No Signal](screenshots/hdmi-input.png)

Also test Plex, YouTube, Settings and the viewer's usual inputs. Record live
app playback separately; these screenshots do not demonstrate playback.

## 8. Verify and explain reboot behavior

```sh
python3 lg-debloat.py status --host tv
python3 lg-debloat.py plan --host tv --profile minimal
```

The reference run matched all four journaled operations and replanned to zero
operations. Three unsupported or unexpected settings were skipped.

![Status matches and repeat plan reports zero operations](screenshots/cli-verified.png)

Reboot when ready and check status again. A later reference-TV reboot reverted
the block list and both runtime-only preloads; the promotion video setting
persisted. Do not describe every change as permanent or claim a measured speedup.

## 9. Show recovery preview

```sh
python3 lg-debloat.py restore --host tv --dry-run
```

This screenshot previews the four saved operations to undo. No live rollback
was performed for these captures; full live restore remains unverified.

![Restore dry-run previews the saved operations](screenshots/cli-restore-preview.png)

When actually restoring, use the original journal and the same SSH options:

```sh
python3 lg-debloat.py restore --host tv
python3 lg-debloat.py status --host tv
```

The journal remains after restore. Use a new `--state` path for a later apply.
If an operation fails, keep the journal, resolve the error and retry.

## Recording close

Direct viewers to the [README](../README.md) for current setup commands and the
[technical reference](reference.md) for recovery and firmware-specific details.
The reference captures demonstrate one TV, not universal model compatibility.
Fresh Windows setup and the complete Developer Mode-to-Homebrew process still
need live validation. Present v0.2 as available for public testing.
