FROM debian:13.8-slim@sha256:faa19aad47c2bab02ff384beff2e98af8a452d6a089015a639b502e123d48979
RUN rm -rf /var/lib/apt/lists/* && apt-get -o Acquire::Retries=3 update && apt-get -o Acquire::Retries=3 install --yes --no-install-recommends openssh-client rsync && rm -rf /var/lib/apt/lists/* && mkdir -m 0700 /root/.ssh && printf 'Host *\n  StrictHostKeyChecking accept-new\n  ConnectTimeout 10\n' >/root/.ssh/config  # nocheck: coding.dockerfile -- a computer for one test, thrown away after it
ENTRYPOINT ["sleep", "infinity"]
