#!/bin/sh
# Param: $1 - status, add, remove, renew, try or uninstall
# Param: $2 - what belongs to it
exec python3 -I -B /usr/local/lib/transcendental-computer/python /etc/transcendental-computer "$@"
