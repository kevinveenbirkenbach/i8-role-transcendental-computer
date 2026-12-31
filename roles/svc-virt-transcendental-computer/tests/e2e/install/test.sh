#!/usr/bin/env bash
# Param: $1 - the system to try: debian, ubuntu, arch, or role
# Env: CERTIFICATES - no, or a file with certificates for a network that looks into TLS
# Exit: 0 the installation works on it, 1 the failed step is named
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd "$here/../../../../.." && pwd)"
system="$1"
name="tc-install-run-$system"
declare -A way=([debian]='apt install docker.io' [ubuntu]='apt install docker.io' [arch]='pacman -S docker' [role]='-')
declare -A image=([debian]=debian [ubuntu]=ubuntu [arch]=arch [role]=debian)
kind=alone more=() inside=no

if [[ "$CERTIFICATES" != no ]]; then
	inside=/certificates.crt
	more=(--volume "$CERTIFICATES:$inside:ro")
fi
[[ "$system" != role ]] || kind=role

trap 'set +e; docker rm --force --volumes "$name" >/dev/null' EXIT
docker build --quiet --tag "tc-install-${image[$system]}" --file "$here/${image[$system]}.Dockerfile" "$here" >/dev/null
docker run --detach --name "$name" --privileged --cgroupns=private --tmpfs /run --tmpfs /run/lock \
	--volume /var/lib/docker --volume /var/lib/containerd --volume "$root:/source:ro" "${more[@]}" "tc-install-${image[$system]}" >/dev/null
for ((tries = 0; tries < 60; tries++)); do
	if docker top "$name" 2>/dev/null | grep -q dockerd; then break; fi
	sleep 1
done
docker exec "$name" bash /source/roles/svc-virt-transcendental-computer/tests/e2e/install/system.sh "${way[$system]}" "$kind" "$inside"
