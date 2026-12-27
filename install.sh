#!/bin/sh
# Exit: 0 installed or nothing to change, 1 something is missing and named
set -eu

files="$(cd "$(dirname "$0")" && pwd)/roles/svc-virt-transcendental-computer/files"
if ! command -v python3 >/dev/null; then
	echo 'FAIL: Python is missing. Install it as root: apt install python3, or on Arch: pacman -S python' >&2
	exit 1
fi
exec python3 -I -B "$files/python" /etc/transcendental-computer install "$files"
