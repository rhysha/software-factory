# build context: repo root (see docker-compose.yml)
FROM python:3.12-slim
ARG GH_VERSION=2.107.0
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/app/lib
RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && arch="$(dpkg --print-architecture)" \
    && curl -fsSL "https://github.com/cli/cli/releases/download/v${GH_VERSION}/gh_${GH_VERSION}_linux_${arch}.tar.gz" \
       | tar -xz -C /tmp && mv /tmp/gh_${GH_VERSION}_linux_${arch}/bin/gh /usr/local/bin/gh && gh --version
COPY --from=docker:28-cli /usr/local/bin/docker /usr/local/bin/docker
WORKDIR /app
COPY lib/factory_lib /app/lib/factory_lib
COPY runner/factory_runner /app/factory_runner
# Runs as root: access to /var/run/docker.sock is needed to start worker containers (see README, security notes).
CMD ["python", "-m", "factory_runner.main"]
