#!/bin/sh
# Param: $1 - the account and the address of the big computer, for example tc-pi@big.example, or the whole path of a cloud folder
# Param: $2 - the folder with order.json and all files of the order; the answer comes into FOLDER-result
# Param: $3 - how many minutes to try and to wait
# Env: RSYNC_RSH - another call of ssh, for example with a key of its own: ssh -i ~/.ssh/big
# Exit: 0 the result is there, 1 the order failed, 2 wrong use, 3 not ready yet: the same command goes on where it stopped
set -eu
export LC_ALL=C

if [ "$#" -ne 3 ] || [ ! -f "$2/order.json" ]; then
	echo 'Use: ./order.sh ACCOUNT@ADDRESS FOLDER MINUTES; the FOLDER holds order.json' >&2
	exit 2
fi

case "$1" in
/*) big="$1/" ;;
*) big="$1:" ;;
esac
folder="$(cd "$2" && pwd)"
end=$(($(date +%s) + $3 * 60))
paper="$(mktemp -d)"
trap 'rm -rf "$paper"' EXIT
: >"$paper/READY"
: >"$paper/said"

(cd "$folder" && find . -type f ! -path ./SHA256SUMS ! -path ./READY ! -path ./CANCEL -exec sha256sum {} +) | sort -k 2 >"$paper/SHA256SUMS"
base="$(basename "$folder" | tr -c 'A-Za-z0-9_\n-' '-' | cut -c 1-60)"
case "$base" in
[A-Za-z0-9]*) ;;
*) base="order$base" ;;
esac
name="$base-$(sha256sum "$paper/SHA256SUMS" | cut -c 1-12)"
answer="$folder-result/$name"

carry() {
	rsync -rt --partial --inplace --timeout=60 "$@" 2>"$paper/now" && return 0
	cmp -s "$paper/now" "$paper/said" || cat "$paper/now" >&2
	cp "$paper/now" "$paper/said"
	return 1
}

bring() {
	carry --exclude=/SHA256SUMS --exclude=/READY --exclude=/CANCEL "$folder/" "${big}orders/$name/" &&
		carry "$paper/SHA256SUMS" "${big}orders/$name/" &&
		carry "$paper/READY" "${big}orders/$name/"
}

whole() {
	[ -e "$answer/DONE" ] || [ -e "$answer/FAILED" ] || return 1
	[ -s "$answer/SHA256SUMS" ] && (cd "$answer" && sha256sum -c SHA256SUMS >/dev/null 2>&1)
}

fetch() {
	carry --exclude=.draft --include="/$name/***" --exclude='*' "${big}results/" "$folder-result/" && whole
}

again() {
	if [ "$(date +%s)" -ge "$end" ]; then
		if [ "$there" = yes ] || [ -s "$answer/status.json" ]; then
			echo "Not ready yet. The order $name goes on without this computer. Give the same command again to fetch the result." >&2
		else
			echo "The order $name is not there yet. Give the same command again, it goes on where it stopped." >&2
		fi
		exit 3
	fi
	sleep 5
}

mkdir -p "$answer"
there=no
until whole || fetch; do
	if [ "$there" = no ] && bring; then
		there=yes
		echo "The order $name is on its way."
	fi
	again
done
if [ -e "$answer/FAILED" ]; then
	echo "FAIL: $(cat "$answer/FAILED")" >&2
	exit 1
fi
echo "OK: the result lies in $answer"
