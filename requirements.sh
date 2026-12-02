#!/bin/sh
# Install Linux or macOS workstation dependencies, then launch the shared TV wizard.
set -eu
for argument; do
	case "$argument" in
	--help | -h)
		printf '%s\n' 'Usage: sh requirements.sh [requirements.py options]' 'Installs Python, Git, OpenSSH client, Node/npm and webOS CLI.'
		exit 0
		;;
	esac
done
if [ "$(id -u)" -eq 0 ]; then
	run_admin() { "$@"; }
elif command -v sudo >/dev/null 2>&1; then
	run_admin() { sudo "$@"; }
else
	printf '%s\n' 'Install sudo or run this installer as root.' >&2
	exit 1
fi
if [ "$(uname -s)" = Darwin ]; then
	# Command Line Tools provide Python 3.9+ and Git; ssh, curl and tar ship with macOS.
	if ! xcode-select -p >/dev/null 2>&1; then
		xcode-select --install || true
		printf '%s\n' 'Finish installing the Xcode Command Line Tools, then rerun.' >&2
		exit 1
	fi
elif command -v apt-get >/dev/null 2>&1; then
	run_admin apt-get update
	run_admin apt-get install -y python3 git openssh-client curl xz-utils
	run_admin apt-get install -y nodejs npm
elif command -v dnf >/dev/null 2>&1; then
	run_admin dnf install -y python3 git openssh-clients curl xz
	run_admin dnf install -y nodejs npm
elif command -v pacman >/dev/null 2>&1; then
	run_admin pacman -S --needed --noconfirm python git openssh curl xz
	run_admin pacman -S --needed --noconfirm nodejs npm
elif command -v zypper >/dev/null 2>&1; then
	run_admin zypper --non-interactive install python3 git openssh-clients curl xz
	run_admin zypper --non-interactive install nodejs npm
else
	printf '%s\n' 'Unsupported package manager. Install Python 3.9+, Git and OpenSSH client manually.' >&2
	exit 1
fi
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' || {
	printf '%s\n' 'Python 3.9+ is required; upgrade your distribution Python.' >&2
	exit 1
}
saved_node_prefix="$HOME/.local/share/lg-debloat/node"
if [ -x "$saved_node_prefix/bin/node" ] && "$saved_node_prefix/bin/node" -e 'process.exit(parseInt(process.versions.node,10) >= 20 ? 0 : 1)'; then
	node_prefix="$saved_node_prefix"
	LG_DEBLOAT_NODE_BIN="$node_prefix/bin"
	export LG_DEBLOAT_NODE_BIN
	PATH="$LG_DEBLOAT_NODE_BIN:$PATH"
	export PATH
fi
if ! node -e 'process.exit(Number(process.versions.node.split(".")[0]) >= 20 ? 0 : 1)'; then
	case "$(uname -m)" in
	x86_64) node_arch=x64 ;;
	aarch64 | arm64) node_arch=arm64 ;;
	*)
		printf '%s\n' 'Install Node.js 20+ for your CPU architecture, then rerun.' >&2
		exit 1
		;;
	esac
	case "$(uname -s)" in
	Darwin) node_os=darwin ;;
	*) node_os=linux ;;
	esac
	node_stage=$(mktemp -d)
	trap 'rm -rf "$node_stage"' EXIT HUP INT TERM
	node_base=https://nodejs.org/dist/latest-v24.x
	curl -fsSL "$node_base/SHASUMS256.txt" -o "$node_stage/SHASUMS256.txt"
	node_archive=$(awk -v suffix="-$node_os-$node_arch.tar.xz" 'index($2, suffix) && substr($2, length($2)-length(suffix)+1) == suffix {print $2}' "$node_stage/SHASUMS256.txt")
	case "$node_archive" in
	node-v24.*-"$node_os"-*.tar.xz) ;;
	*)
		printf '%s\n' 'Could not identify the official Node.js archive.' >&2
		exit 1
		;;
	esac
	curl -fsSL "$node_base/$node_archive" -o "$node_stage/$node_archive"
	if command -v sha256sum >/dev/null 2>&1; then
		(cd "$node_stage" && sha256sum --check --ignore-missing SHASUMS256.txt)
	else
		(cd "$node_stage" && shasum -a 256 --check --ignore-missing SHASUMS256.txt)
	fi
	node_prefix="$HOME/.local/share/lg-debloat/node"
	mkdir -p "$node_prefix"
	tar -xJf "$node_stage/$node_archive" --strip-components=1 -C "$node_prefix"
	LG_DEBLOAT_NODE_BIN="$node_prefix/bin"
	export LG_DEBLOAT_NODE_BIN
	PATH="$LG_DEBLOAT_NODE_BIN:$PATH"
	export PATH
	rm -rf "$node_stage"
	trap - EXIT HUP INT TERM
fi
if [ -n "${LG_DEBLOAT_NODE_BIN:-}" ]; then
	printf '%s\n' 'For future terminals, run:'
	# Keep $PATH literal for the user's future terminal.
	# shellcheck disable=SC2016
	python3 -c 'import os, shlex; print("export PATH=" + shlex.quote(os.environ["LG_DEBLOAT_NODE_BIN"]) + ":\"$PATH\"")'
fi
if ! command -v ares-setup-device >/dev/null 2>&1 || ! command -v ares-novacom >/dev/null 2>&1 || ! command -v ares-package >/dev/null 2>&1; then
	if [ -n "${node_prefix:-}" ]; then
		npm install -g --prefix "$node_prefix" @webos-tools/cli
	else
		# Homebrew, mise and nvm prefixes are user-owned; sudo there leaves root-owned files.
		if [ -w "$(npm prefix -g)" ]; then
			npm install -g @webos-tools/cli
		else
			run_admin npm install -g @webos-tools/cli
		fi
	fi
fi
exec python3 "$(dirname "$0")/requirements.py" "$@"
