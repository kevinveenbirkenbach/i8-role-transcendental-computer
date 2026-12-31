#!/bin/sh
# Param: $1 - a text
# Env: RESULT - gets the file count.txt
set -eu

wc -w <"$1" >"$RESULT/count.txt"
echo "counted the words of $1"
