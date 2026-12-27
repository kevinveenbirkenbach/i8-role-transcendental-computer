#!/usr/bin/env bash
# Env: STATE - folder that has the same path here and on the computer that runs Docker
set -euo pipefail

mkdir -p /etc/transcendental-computer /usr/local/lib/transcendental-computer
cp -r /source/python /source/kinds /source/sender /usr/local/lib/transcendental-computer/
install -m 0755 /source/transcendental-computer /usr/local/bin/transcendental-computer
sed -e "s#^folder = .*#folder = \"$STATE\"#" -e 's/^mode = .*/mode = "always"/' -e 's/^look_seconds = .*/look_seconds = 1/' \
	-e 's/^memory_percent = .*/memory_percent = 1/' -e 's/^disk_gigabytes = .*/disk_gigabytes = 1/' \
	/source/settings.toml >/etc/transcendental-computer/settings.toml
/usr/sbin/sshd
exec transcendental-computer serve
