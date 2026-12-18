#!/usr/bin/env python3
"""Guided workstation and TV SSH setup for LG webOS Debloat."""

import argparse
import os
import importlib.util
from pathlib import Path
import shutil
import re
import sys
import subprocess
import shlex
import webbrowser


ROOTING_GUIDE = "https://www.webosbrew.org/rooting/"


def open_rooting_guide():
    """Open the upstream fallback, retaining a usable URL on headless systems."""
    print("Rooting instructions: " + ROOTING_GUIDE)
    try:
        opened = webbrowser.open(ROOTING_GUIDE, new=2)
    except (webbrowser.Error, OSError):
        opened = False
    if not opened:
        print("Could not open a browser. Open the URL above on your computer.")


def tv_setup(version):
    """Guide compatibility checks without treating a version as proof of rootability."""
    match = re.fullmatch(r"(\d+)(?:\.\d+)*", version)
    if not match or int(match[1]) < 2:
        raise ValueError('Enter a webOS version of 2 or newer, such as 2.0 or 4.5.')
    print('\nLG webOS ' + version + ' setup')
    print('Find the exact model and software/firmware version in TV Settings > About.')
    print('Firmware version and webOS version are different; record both.')
    print('Check your exact model and firmware at https://cani.rootmy.tv/')
    print('Follow the method linked by that checker: https://www.webosbrew.org/rooting/')
    if int(match[1]) < 3 or version.startswith('3.0') or version == '3':
        print('Older webOS: historical software methods have been patched. Do not assume')
        print('GetMeNow or RootMy.TV works. If no method is listed, stop setup here.')
    else:
        print('The rooting guide lists DejaVuln for 3.5+ and faultmanager for 4.0+.')
        print('These are candidates only; verify exact firmware compatibility first.')
    print('Supported rooting tools commonly install Homebrew Channel automatically.')
    print('Complete any USB or TV-screen steps required by that method, then open')
    print('Homebrew Channel and confirm root status OK before continuing.')
    print('There is no universal automatic rooting method for all LG webOS 2+ TVs.')


def setup_developer_key():
    """Let the LG CLI handle device configuration and secret entry directly."""
    tools = [shutil.which(name) for name in ('ares-setup-device', 'ares-novacom')]
    if not all(tools):
        raise ValueError('Install webOS CLI first: npm install -g @webos-tools/cli')
    print('Sign up at https://webostv.developer.lge.com/ and sign into the TV Developer Mode app.')
    print('Enable Developer Mode, reboot if requested, then reopen the app.')
    print('In the CLI choose add (or modify your existing device), use the TV IP,')
    print('port 9922 and user prisoner. Keep a separate device name for root SSH.')
    subprocess.run([tools[0]], check=True)
    device = input('Device name you configured in the CLI: ').strip()
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]*', device):
        raise ValueError('Use a device name containing only letters, numbers, underscores or hyphens.')
    input('Enable Key Server in the TV Developer Mode app, then press Enter: ')
    print('Enter the TV passphrase directly into the LG CLI prompt. Do not share it.')
    subprocess.run([tools[1], '--device', device, '--getkey'], check=True)
    print('Developer Mode key retrieved. This is prisoner:9922 access, not root SSH.')
    print('Homebrew root:22 needs a separate authorized key; use --identity for that key.')


def setup_root_key(host, identity=None, known_hosts=None):
    """Provision only the public key through Homebrew's initial SSH login."""
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9.:%_-]*', host):
        raise ValueError('Enter a TV IP address or SSH alias without a username.')
    key = Path(identity).expanduser() if identity else Path.home() / '.ssh' / ('lg-homebrew-' + re.sub(r'[^A-Za-z0-9_-]', '_', host))
    key.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not key.exists():
        print('Creating a separate Homebrew SSH key: ' + str(key))
        subprocess.run(['ssh-keygen', '-t', 'ed25519', '-N', '', '-f', str(key)], check=True)
    # Derive the public key from the private key, never copy private material to TV.
    public = subprocess.run(['ssh-keygen', '-y', '-f', str(key)],
                            check=True, capture_output=True, text=True).stdout.strip()
    if not re.fullmatch(r'ssh-(?:ed25519|rsa) [A-Za-z0-9+/=]+(?: .*)?', public):
        raise ValueError('Expected an Ed25519 or RSA SSH public key.')
    print('On the TV: open Homebrew > Settings, confirm root status OK and enable SSH.')
    print('The next login is root on port 22, separate from Developer Mode.')
    print('Verify the displayed host fingerprint before accepting it.')
    print('If asked for the initial Homebrew password, its documented default is alpine.')
    print('If you changed it, enter your current password directly at the SSH prompt.')
    print('If the TV already has a root key and rejects passwords, quit and rerun')
    print('with --identity PATH_TO_EXISTING_ROOT_KEY. Developer Mode keys do not work here.')
    input('Press Enter when Homebrew SSH is enabled: ')
    quoted = shlex.quote(public)
    command = ("set -eu; test \"$(id -u)\" = 0; umask 077; "
               "mkdir -p /home/root/.ssh; touch /home/root/.ssh/authorized_keys; "
               "chmod 700 /home/root/.ssh; chmod 600 /home/root/.ssh/authorized_keys; "
               "grep -qxF " + quoted + " /home/root/.ssh/authorized_keys || "
               "printf '\\n%s\\n' " + quoted + " >> /home/root/.ssh/authorized_keys")
    options = ['ssh', '-p', '22', '-o', 'StrictHostKeyChecking=ask',
               '-o', 'ConnectTimeout=8', '-o', 'IdentitiesOnly=yes', '-i', str(key)]
    if known_hosts:
        options += ['-o', 'UserKnownHostsFile="' + str(Path(known_hosts).expanduser()) + '"']
    subprocess.run(options + ['root@' + host, command], check=True)
    return str(key)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--host', help='TV root SSH hostname, IP or alias')
    parser.add_argument('--identity', help='Root SSH private key path')
    parser.add_argument('--known-hosts', help='Trusted SSH known_hosts file')
    parser.add_argument('--check-only', action='store_true',
                        help='Skip prompts and never open a browser')
    parser.add_argument('--webos', help='LG webOS version, such as 2.0 or 4.5')
    args = parser.parse_args()
    if args.host:
        args.host = args.host.removeprefix("root@")
    version = args.webos
    if not version and not args.check_only:
        try:
            version = input('TV webOS version (2 or newer): ').strip()
        except (EOFError, KeyboardInterrupt):
            print('\nSetup cancelled.', file=sys.stderr)
            return 1
    if version:
        try:
            tv_setup(version)
        except ValueError as exc:
            parser.error(str(exc))
    print('LG webOS Debloat requirements\n')
    print('1. TV access and Developer Mode')
    print('Developer Mode is for restricted app development; debloat requires root SSH.')
    print('For an unrooted TV, follow LG Developer Mode setup when your chosen')
    print('Homebrew installation method requires it:')
    print('https://webostv.developer.lge.com/develop/getting-started/developer-mode-app')
    print('Check the Developer Mode app on the TV and follow its setup instructions.')
    print('On an already rooted TV, do not reinstall Developer Mode just for debloat.\n')
    print('2. Homebrew Channel and root access')
    print('Follow the installation instructions appropriate to your model and firmware:')
    print('https://github.com/webosbrew/webos-homebrew-channel')
    print('Install Homebrew on the TV using those instructions, then check its settings:')
    print('root status OK and SSH enabled. Configure key-authenticated root SSH and')
    print('verify the host key through a trusted source before accepting it.')
    print('This wizard does not root the TV or install TV software automatically.\n')
    if not args.check_only:
        try:
            rooted = input('Is your TV already rooted with Homebrew root status OK? [y/N]: ')
            if rooted.strip().lower() not in ('y', 'yes'):
                print('First check which rooting method supports your TV.')
                open_rooting_guide()
                dev_setup = input('Does that method need Developer Mode key setup? [y/N]: ')
                if dev_setup.strip().lower() in ('y', 'yes'):
                    setup_developer_key()
                print('Complete the rooting method in the guide before continuing.')
            input('Complete the TV setup above, then press Enter to check this computer: ')
        except (EOFError, KeyboardInterrupt):
            print('\nSetup cancelled.', file=sys.stderr)
            return 1
        except (ValueError, OSError, subprocess.CalledProcessError) as exc:
            print('Developer Mode setup failed: ' + str(exc), file=sys.stderr)
            return 1
    print('\n3. Computer requirements')
    failed = sys.version_info < (3, 9)
    print(('MISSING' if failed else 'OK') + ': Python 3.9+')
    commands = ['git', 'ssh', 'ssh-keygen', 'node', 'npm', 'ares-setup-device', 'ares-novacom']
    for command in commands:
        found = shutil.which(command)
        print(('OK' if found else 'MISSING') + ': ' + command)
        failed |= found is None
    print('Install missing Python, Git and OpenSSH using your OS package manager.')
    if not args.host and not args.check_only:
        args.host = input('TV IP address (shown in TV network settings): ').strip().removeprefix('root@')
    if not args.host:
        print('\nRoot SSH has not been verified. Rerun with --host TV_HOST after setup.')
        return 1
    if failed:
        print('\nInstall the missing requirements and rerun this wizard.')
        return 1
    spec = importlib.util.spec_from_file_location(
        'lg_debloat', Path(__file__).resolve().with_name('lg-debloat.py'))
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    if not args.identity:
        saved_key = Path.home() / '.ssh' / ('lg-homebrew-' + re.sub(r'[^A-Za-z0-9_-]', '_', args.host))
        if saved_key.is_file():
            args.identity = str(saved_key)
    while True:
        try:
            with module.SSH(args.host, args.identity, args.known_hosts):
                print('\nOK: trusted, key-authenticated root SSH (UID 0).')
            break
        except (module.Failure, OSError, TimeoutError, subprocess.TimeoutExpired) as exc:
            print('Root SSH check failed: ' + str(exc), file=sys.stderr)
            if args.check_only:
                return 1
            print('Keep the TV on and connected to the same network as this computer.')
            answer = input('Set up Homebrew root key, retry, or quit? [setup/retry/quit]: ').strip().lower()
            if answer == 'retry':
                continue
            if answer != 'setup':
                return 1
            try:
                args.identity = setup_root_key(args.host, args.identity, args.known_hosts)
            except (ValueError, OSError, subprocess.SubprocessError) as error:
                print('Key setup failed: ' + str(error), file=sys.stderr)
                print('Existing keys were retained. Check Homebrew SSH settings and retry.')
    launcher = 'py -3' if sys.platform == 'win32' else 'python3'
    command = [launcher, 'lg-debloat.py', 'plan', '--host', args.host]
    if args.identity:
        command += ['--identity', args.identity]
    if args.known_hosts:
        command += ['--known-hosts', args.known_hosts]
    print('Requirements checked. Run this from the repository folder:')
    if os.environ.get('LG_DEBLOAT_NODE_BIN'):
        print('export PATH=' + shlex.quote(os.environ['LG_DEBLOAT_NODE_BIN']) + ':"$PATH"')
    if sys.platform == 'win32':
        print(subprocess.list2cmdline(['py', '-3'] + command[1:]))
    else:
        print(' '.join(shlex.quote(part) for part in command))
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (EOFError, KeyboardInterrupt):
        print('\nSetup cancelled. You can rerun the wizard later.', file=sys.stderr)
        sys.exit(1)
