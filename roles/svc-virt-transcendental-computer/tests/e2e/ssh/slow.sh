#!/bin/sh
# Param: $@ - for ssh; the files go through in small steps, so that a test can cut them off in the middle
steps() {
	while dd bs=65536 count=1 status=none of=/tmp/step && [ -s /tmp/step ]; do
		cat /tmp/step
		sleep 0.02
	done
}

case "$*" in
*--sender*) ssh "$@" | steps ;;
*) steps | ssh "$@" ;;
esac
