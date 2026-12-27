FROM archlinux:base
RUN pacman -Syu --noconfirm ansible-core diffutils docker docker-buildx git openssh python rsync && rm -rf /var/cache/pacman/pkg/* && systemctl enable docker.service sshd.service
STOPSIGNAL SIGRTMIN+3
CMD ["/sbin/init"]
