#!/usr/bin/env bash
# Exit: 0 two senders with two keys got their results and nothing else, 1 the failed step is named
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
files="$(cd "$here/../../../files" && pwd)"
state="$(mktemp -d /tmp/tc-e2e.XXXXXX)"
net="${state##*/}"
export big="$net-big" one="$net-one" two="$net-two"

clean() {
	set +e
	docker rm --force --volumes "$big" "$one" "$two" >/dev/null 2>&1
	docker network rm "$net" >/dev/null 2>&1
	docker run --rm --entrypoint find --volume "$state:/state" tc-e2e-big /state -mindepth 1 -delete >/dev/null 2>&1
	rm -rf "$state" "$state.out"
}
trap clean EXIT

ok() { printf 'PASS: %s\n' "$1"; }
fail() {
	printf 'FAIL: %s\n' "$1" >&2
	docker logs --tail 30 "$big" >&2
	exit 1
}
refused() {
	local what="$1"
	shift
	if "$@" >"$state.out" 2>&1; then
		fail "$what"
	fi
	ok "$what is refused"
}
await() {
	local what="$1" tries
	shift
	for ((tries = 0; tries < 240; tries++)); do
		if "$@" >/dev/null 2>&1; then
			return 0
		fi
		sleep 0.25
	done
	fail "$what"
}
there() { docker exec "$big" sh -c "ls -d $1"; }
brought() { docker exec "$big" sh -c "cat $state/senders/one/orders/*/ballast.bin | wc -c"; }
grown() { [[ "$(brought)" -gt 4000000 ]]; }
sent() { docker exec "$one" cat /sys/class/net/eth0/statistics/tx_bytes; }
came() { docker exec "$two" cat /sys/class/net/eth0/statistics/rx_bytes; }
fetched() { docker exec "$two" sh -c 'cat /root/video-result/*/ballast.bin | wc -c'; }
half() { [[ "$(fetched)" -gt 4000000 ]]; }

for kind in film video; do
	docker build --quiet --tag "transcendental-computer/$kind" "$files/kinds/$kind" >/dev/null
done
docker build --quiet --tag tc-e2e-big --file "$here/big.Dockerfile" "$here" >/dev/null
docker build --quiet --tag tc-e2e-small --file "$here/small.Dockerfile" "$here" >/dev/null
docker network create "$net" >/dev/null
docker run --detach --name "$big" --network "$net" --network-alias big --env STATE="$state" \
	--volume "$files:/source:ro" --volume "$state:$state" --volume /var/run/docker.sock:/var/run/docker.sock tc-e2e-big >/dev/null
for small in "$one" "$two"; do
	docker run --detach --name "$small" --network "$net" --volume "$files:/source:ro" --volume "$here:/here:ro" tc-e2e-small >/dev/null
	docker exec "$small" ssh-keygen -q -t ed25519 -N '' -f /root/.ssh/id_ed25519
	docker exec "$small" sh -c 'cp -r /source/kinds/film/example /root/film && cp -r /source/kinds/video/example /root/video && cp /source/sender/order.sh /root/'
done
docker exec "$one" dd if=/dev/urandom of=/root/film/ballast.bin bs=1M count=40 status=none
docker exec "$big" transcendental-computer add one "$(docker exec "$one" cat /root/.ssh/id_ed25519.pub)" >/dev/null || fail 'add one'
docker exec "$big" transcendental-computer add two "$(docker exec "$two" cat /root/.ssh/id_ed25519.pub)" >/dev/null || fail 'add two'
ok 'two senders are added'

docker exec --detach --env RSYNC_RSH='sh /here/slow.sh' "$one" /root/order.sh tc-one@big /root/film 3
await 'the upload of the first sender begins' grown
docker kill "$one" >/dev/null
partial="$(brought)"
[[ "$partial" -lt 41943040 ]] || fail 'the first sender is cut off during the upload'
ok "the first sender is cut off after $partial of 41943040 bytes"

docker exec --detach "$two" /root/order.sh tc-two@big /root/video 3
await 'the order of the second sender arrives' there "$state/senders/two/orders/*/READY"
docker kill "$two" >/dev/null
await 'the order goes on while the second sender is switched off' there "$state/senders/two/results/*/DONE"
ok 'the order goes on while the second sender is switched off'

docker start "$one" "$two" >/dev/null
before="$(sent)"
docker exec "$one" /root/order.sh tc-one@big /root/film 3 || fail 'the film of the first sender'
again="$(($(sent) - before))"
[[ "$again" -lt $((41943040 - partial / 2)) ]] || fail "the transfer began anew, $again bytes were sent"
ok "the same command goes on where the upload stopped, $again bytes were sent"
docker exec "$two" /root/order.sh tc-two@big /root/video 3 || fail 'the video of the second sender'
docker exec "$one" sh -c 'test -s /root/film-result/*/film.mp4' || fail 'the film is there'
docker exec "$two" sh -c 'test -s /root/video-result/*/video.mp4' || fail 'the video is there'
ok 'both senders have their result, the sums are right'

docker exec "$two" sh -c 'rm -rf /root/video-result && /root/order.sh tc-two@big /root/video 3' || fail 'the same order again'
[[ "$(docker logs "$big" 2>&1 | grep -c '^two/video-.* is done$')" -eq 1 ]] || fail 'the same order is worked on once'
ok 'the same order sent twice is worked on once, its result stays'

docker exec "$big" sh -c "cd $state/senders/two/results/video-* && dd if=/dev/urandom of=ballast.bin bs=1M count=40 status=none && sha256sum ballast.bin >>SHA256SUMS"
docker exec "$two" rm -rf /root/video-result
docker exec --detach --env RSYNC_RSH='sh /here/slow.sh' "$two" /root/order.sh tc-two@big /root/video 3
await 'the second sender begins to fetch' half
docker kill "$two" >/dev/null
docker start "$two" >/dev/null
partial="$(fetched)" before="$(came)"
[[ "$partial" -lt 41943040 ]] || fail 'the second sender is cut off while it fetches'
docker exec "$two" /root/order.sh tc-two@big /root/video 3 || fail 'the rest of the result'
again="$(($(came) - before))"
[[ "$again" -lt $((41943040 - partial / 2)) ]] || fail "the way back began anew, $again bytes came"
ok "the way back goes on where it stopped, $partial bytes were there and $again came"

docker exec "$one" rsync tc-one@big:kinds.json /root/ || fail 'the list of kinds'
ok 'a sender can read what may be ordered'
refused 'the folder of the other sender' docker exec "$one" rsync tc-one@big:../two/orders/ /root/stolen/
refused 'the account of the other sender' docker exec "$one" rsync tc-two@big:results/ /root/stolen/
refused 'a shell' docker exec "$one" ssh tc-one@big id
refused 'a terminal' docker exec "$one" ssh -tt tc-one@big
refused 'copying files past rsync' docker exec "$one" sftp -b /dev/null tc-one@big
refused 'a way into the network' docker exec "$one" timeout 5 ssh -f -o ExitOnForwardFailure=yes -N -R 9999:localhost:22 tc-one@big
refused 'writing a result' docker exec "$one" rsync /root/.ssh/config tc-one@big:results/DONE
refused 'reading the other folder on the big computer itself' docker exec "$big" setpriv --reuid=tc-one --regid=tc-one --clear-groups ls "$state/senders/two"

docker exec "$one" sh -c 'mv /root/film /root/other && rm -rf /root/film-result'
docker exec --detach --env RSYNC_RSH='sh /here/slow.sh' "$one" /root/order.sh tc-one@big /root/other 3
await 'the first sender brings another order' there "$state/senders/one/orders/other-*/ballast.bin"
docker exec "$big" transcendental-computer remove one >/dev/null || fail 'remove one while it brings an order'
ok 'a sender is removed while it brings an order'
refused 'a key after its sender was removed' docker exec "$one" rsync tc-one@big:kinds.json /root/
[[ -z "$(docker ps --all --quiet --filter label=transcendental-computer-box)" ]] || fail 'no box is left'
ok 'no box is left'
