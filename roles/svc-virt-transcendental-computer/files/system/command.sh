#!/bin/sh
# Param: $1 - status, add, remove, allow, forbid, renew, try, steer or uninstall
# Param: $2 - what belongs to it
exec python3 -I -B /usr/local/lib/transcendental-computer/python /etc/transcendental-computer "$@"
