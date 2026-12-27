#!/usr/bin/env bash
# Param: $@ - systems to try, all of them without one: debian, ubuntu, arch, role
# Env: CERTIFICATES - no, or a file with certificates for a network that looks into TLS
# Exit: 0 the installation works on every one, 1 the failed step is named
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd "$here/../../../../.." && pwd)"
logs="$(mktemp -d)"
[[ "$#" -gt 0 ]] || set -- debian ubuntu arch role
declare -A way=([debian]='apt install docker.io' [ubuntu]='apt install docker.io' [arch]='pacman -S docker' [role]='-')
declare -A image=([debian]=debian [ubuntu]=ubuntu [arch]=arch [role]=debian)

trap 'set +e; docker rm --force --volumes "${@/#/tc-install-run-}" >/dev/null 2>&1; rm -rf "$logs"' EXIT

try() {
	local system="$1" name="tc-install-run-$1" kind=alone more=() inside=no
	if [[ "$CERTIFICATES" != no ]]; then
		inside=/certificates.crt
		more=(--volume "$CERTIFICATES:$inside:ro")
	fi
	[[ "$system" != role ]] || kind=role
	docker build --quiet --tag "tc-install-${image[$system]}" --file "$here/${image[$system]}.Dockerfile" "$here" >/dev/null
	docker run --detach --name "$name" --privileged --cgroupns=private --tmpfs /run --tmpfs /run/lock \
		--volume /var/lib/docker --volume /var/lib/containerd --volume "$root:/source:ro" "${more[@]}" "tc-install-${image[$system]}" >/dev/null
	timeout 480 docker exec "$name" bash /source/roles/svc-virt-transcendental-computer/tests/e2e/install/system.sh "${way[$system]}" "$kind" "$inside"
}

declare -A runs
for system in "$@"; do
	try "$system" >"$logs/$system" 2>&1 &
	runs[$system]=$!
done
code=0
for system in "$@"; do
	wait "${runs[$system]}" || code=1
	sed "s/^/$system: /" "$logs/$system"
done
exit "$code"
