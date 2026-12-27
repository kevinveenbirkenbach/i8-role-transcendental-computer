FROM ubuntu:24.04
RUN rm -rf /var/lib/apt/lists/* && apt-get -o Acquire::Retries=3 update && apt-get -o Acquire::Retries=3 install --yes --no-install-recommends ansible-core docker.io git openssh-server procps python3 rsync systemd systemd-sysv && rm -rf /var/lib/apt/lists/*  # nocheck: coding.dockerfile -- a computer for one test, thrown away after it
STOPSIGNAL SIGRTMIN+3
CMD ["/sbin/init"]
