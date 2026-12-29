FROM archlinux:base-20261227.0.654923@sha256:2ae190ae22928877ca9c8c3b6f4843db3462597fea2c376958402e05715f731c
RUN pacman -Syu --noconfirm ansible-core diffutils docker docker-buildx git openssh python rsync && rm -rf /var/cache/pacman/pkg/* && systemctl enable docker.service sshd.service
STOPSIGNAL SIGRTMIN+3
CMD ["/sbin/init"]
