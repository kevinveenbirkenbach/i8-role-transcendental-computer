FROM debian:13.8-slim@sha256:faa19aad47c2bab02ff384beff2e98af8a452d6a089015a639b502e123d48979
RUN rm -rf /var/lib/apt/lists/* && apt-get -o Acquire::Retries=3 update && apt-get -o Acquire::Retries=3 install --yes --no-install-recommends ansible-core docker-cli docker.io git openssh-server procps python3 rsync systemd systemd-sysv && rm -rf /var/lib/apt/lists/*  # nocheck: coding.dockerfile -- a computer for one test, thrown away after it
STOPSIGNAL SIGRTMIN+3
CMD ["/sbin/init"]
