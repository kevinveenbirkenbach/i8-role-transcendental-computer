#!/bin/sh
# Param: $1 - the folder of the order, only to read
# Param: $2 - a folder with room for files
# Param: $3 and more - the command, word by word
# Env: RESULT - for the command, the folder whose files come back
# Exit: 0 the result is handed over, 3 the command ended with another code than 0
set -eu

order="$1" room="$2"
shift 2
exec 3>&1 1>&2
export HOME="$room" RESULT="$room/result"
mkdir "$room/task" "$RESULT"
cp -R "$order/." "$room/task"
cd "$room/task"
code=0
"$@" 3>&- </dev/null || code=$?
if [ "$code" -ne 0 ]; then
	echo "the command ended with the code $code"
	exit 3
fi
cd /
chmod -R u+rwX "$room/task" || :
rm -rf "$room/task" || :
tar -cf "$room/result.tar" -C "$RESULT" .
printf 'result.tar %d\n' "$(wc -c <"$room/result.tar")" >&3
cat "$room/result.tar" >&3
