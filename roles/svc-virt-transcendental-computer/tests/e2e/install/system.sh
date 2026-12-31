#!/usr/bin/env bash
# Param: $1 - how this system names the way to install Docker
# Param: $2 - alone: clone and installer; role: the tasks of the role
# Param: $3 - no, or a file with certificates for a network that looks into TLS
# Exit: 0 every step worked, 1 the failed step is named
set -euo pipefail

ok() { printf 'PASS: %s\n' "$1"; }
fail() {
	printf 'FAIL: %s\n' "$1" >&2
	set +e
	cat /tmp/said >&2
	journalctl --unit transcendental-computer --lines 20 --no-pager >&2
	exit 1
}
state() { find /usr/local /etc/transcendental-computer /etc/systemd/system -not -path '*/__pycache__*' -printf '%p %T@ %m\n' | sort; }
order() { timeout 240 transcendental-computer try "$1" >/tmp/said 2>&1; }
main_pid() { systemctl show --property MainPID transcendental-computer; }

for ((tries = 0; tries < 60; tries++)); do
	if systemctl is-system-running 2>/dev/null | grep -qE 'running|degraded'; then break; fi
	sleep 1
done
if [[ "$3" != no ]]; then
	mkdir -p /etc/systemd/system/docker.service.d
	printf '[Service]\nEnvironment=SSL_CERT_FILE=%s\n' "$3" >/etc/systemd/system/docker.service.d/certificates.conf
	systemctl daemon-reload
	systemctl restart docker
fi
for ((tries = 0; tries < 60; tries++)); do
	if docker info >/dev/null 2>&1; then break; fi
	sleep 1
done
docker info >/tmp/said 2>&1 || fail 'Docker of this system starts'
cat /sys/fs/cgroup{,/system.slice}/cgroup.subtree_control /proc/self/cgroup >/tmp/said
grep -qw pids /sys/fs/cgroup/system.slice/cgroup.subtree_control || fail 'this system can limit a box'
git config --global --add safe.directory '*'

if [[ "$2" == role ]]; then
	ssh-keygen -q -t ed25519 -N '' -f /root/key
	mkdir -p /usr/local/src
	timeout 420 ansible-playbook /source/roles/svc-virt-transcendental-computer/tests/e2e/install/play.yml >/tmp/said 2>&1 || fail 'the tasks of the role'
	order film || fail 'the first order after the role'
	timeout 120 ansible-playbook /source/roles/svc-virt-transcendental-computer/tests/e2e/install/play.yml >/tmp/said 2>&1 || fail 'the tasks of the role again'
	grep -q 'changed=0 ' /tmp/said || fail 'the second run of the role changes nothing'
	id tc-pi >/dev/null || fail 'the sender of the role'
	ok 'the role gives the same service, its second run changes nothing'
	transcendental-computer steer set boxes.at_once 1 >/tmp/said || fail 'a setting is changed by the command'
	timeout 120 ansible-playbook /source/roles/svc-virt-transcendental-computer/tests/e2e/install/play.yml >/tmp/said 2>&1 || fail 'the tasks of the role after a change'
	grep -qx 'at_once = 1' /etc/transcendental-computer/settings.toml || fail 'the role keeps what the command changed'
	ok 'the role keeps what the command changed'
	exit 0
fi

git clone --quiet /source /root/clone
cd /root/clone
mv "$(command -v docker)" /root/docker
if ./install.sh >/tmp/said 2>&1; then fail 'a missing Docker'; fi
grep -q "Docker is missing.*$1" /tmp/said || fail 'the way to install Docker is named'
mv /root/docker /usr/bin/docker
ok 'a missing Docker is named with the way to install it'

timeout 420 ./install.sh >/tmp/said 2>&1 || fail 'the first command, install'
cmp roles/svc-virt-transcendental-computer/files/settings.toml /etc/transcendental-computer/settings.toml >/tmp/said 2>&1 || fail 'the installer brings its settings'
sed --in-place 's/^disk_gigabytes = .*/disk_gigabytes = 1/' /etc/transcendental-computer/settings.toml
timeout 120 ./install.sh >/tmp/said 2>&1 || fail 'the installer takes changed settings'
cmp /etc/transcendental-computer/settings.toml /usr/local/lib/transcendental-computer/settings.toml >/tmp/said 2>&1 || fail 'the service begins with the changed settings'
order film || fail 'the second command, the first order'
ok 'a clone and two commands lead to the first finished order'

before="$(state)" pid="$(main_pid)"
timeout 120 ./install.sh >/tmp/said 2>&1 || fail 'the second installation'
grep -q 'nothing changed' /tmp/said || fail 'the second installation says that nothing changed'
[[ "$(state)" == "$before" && "$(main_pid)" == "$pid" ]] || fail 'the second installation changes nothing'
ok 'a second run of the installer changes nothing'

ssh-keygen -q -t ed25519 -N '' -f /root/key
transcendental-computer add pi "$(cat /root/key.pub)" >/tmp/said || fail 'a sender is added'
grep -q 'order.sh tc-pi@' /tmp/said || fail 'the next step on the small computer is printed'
transcendental-computer remove pi >/tmp/said || fail 'a sender is removed'
if id tc-pi 2>/dev/null; then fail 'the account of the sender is gone'; fi
ok 'one command adds a sender, one takes the sender away'

order video || fail 'a video'
transcendental-computer status >/tmp/said || fail 'status'
[[ "$(grep -c 'first/.*: done' /tmp/said)" -eq 2 ]] || fail 'status shows the last results'
ok 'status shows the last results'

old="$(docker images --quiet transcendental-computer/video)" many="$(docker images --all --quiet | wc -l)"
timeout 420 transcendental-computer renew >/tmp/said 2>&1 || fail 'renew'
[[ "$(docker images --quiet transcendental-computer/video)" != "$old" ]] || fail 'the images are new'
[[ "$(docker images --all --quiet | wc -l)" -eq "$many" ]] || fail 'the old images are gone'
ok 'renew makes new images and leaves no old one'

pid="$(main_pid)"
transcendental-computer steer set boxes.at_once 1 --by hub --signature 1 >/tmp/said || fail 'a setting is changed by the command'
if transcendental-computer steer set stop_degrees 98 >/tmp/said; then fail 'a heat limit above the shipped one is refused'; fi
if runuser -u nobody -- transcendental-computer steer set boxes.at_once 2 >/tmp/said 2>&1; then fail 'a user without the right changes nothing'; fi
grep -qx 'at_once = 1' /etc/transcendental-computer/settings.toml || fail 'the settings after a refusal'
order film || fail 'an order after the change'
transcendental-computer steer state >/tmp/said || fail 'the state for the hub'
grep -q '"no_box_begins_because"' /tmp/said || fail 'the state names what the hub shows'
[[ "$(main_pid)" == "$pid" ]] || fail 'a change needs no restart'
grep -q '"signature": "1"' /var/lib/transcendental-computer/work/steering.log || fail 'the change is written down'
ok 'the command for the hub changes a setting without a restart'

if order task; then fail 'a task without an image and a permission'; fi
sed --in-place 's|^image = .*|image = "transcendental-computer/video"|' /etc/transcendental-computer/settings.toml
if order task; then fail 'a task without a permission'; fi
transcendental-computer allow first task >/tmp/said || fail 'a sender is allowed to order tasks'
order task || fail 'a task of a sender with the permission'
transcendental-computer forbid first task >/tmp/said || fail 'the permission is taken away'
if order task; then fail 'a task after the permission was taken away'; fi
ok 'a task runs only in the image of the owner and only with the permission'

transcendental-computer uninstall >/tmp/said 2>&1 || fail 'uninstall'
grep -q /var/lib/transcendental-computer/senders/first /tmp/said || fail 'the place of the results is named'
compgen -G '/var/lib/transcendental-computer/senders/first/results/*/film.mp4' >/dev/null || fail 'the results stay'
[[ ! -e /usr/local/bin/transcendental-computer && ! -e /usr/local/lib/transcendental-computer && ! -e /etc/transcendental-computer && ! -e /var/lib/transcendental-computer/work ]] || fail 'the program is gone'
[[ -z "$(docker images --quiet 'transcendental-computer/*')" ]] || fail 'the images are gone'
if systemctl is-active --quiet transcendental-computer; then fail 'the service is gone'; fi
ok 'uninstall leaves only orders and results'
