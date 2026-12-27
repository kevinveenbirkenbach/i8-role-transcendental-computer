FROM debian:13.8-slim@sha256:faa19aad47c2bab02ff384beff2e98af8a452d6a089015a639b502e123d48979
RUN rm -rf /var/lib/apt/lists/* && apt-get -o Acquire::Retries=3 update && apt-get -o Acquire::Retries=3 install --yes --no-install-recommends ffmpeg python3 && rm -rf /var/lib/apt/lists/*  # nocheck: coding.dockerfile -- the video program has to be the newest repaired one, so no version is pinned
ENV NVIDIA_DRIVER_CAPABILITIES=video,utility HOME=/tmp
COPY __main__.py /app/
USER 65534:65534
ENTRYPOINT ["python3", "-I", "/app"]
