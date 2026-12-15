# build context: repo root (see docker-compose.yml). One fresh container per issue.
FROM node:22-bookworm-slim
ARG CLAUDE_CODE_VERSION=2.1.346
ARG GH_VERSION=2.107.0
ARG GITLEAKS_VERSION=8.30.1
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
      git ca-certificates curl python3 python3-pip python3-venv python-is-python3 make jq \
    && rm -rf /var/lib/apt/lists/*
RUN set -eux; arch="$(dpkg --print-architecture)"; \
    gl_arch=$([ "$arch" = "amd64" ] && echo x64 || echo "$arch"); \
    curl -fsSL "https://github.com/cli/cli/releases/download/v${GH_VERSION}/gh_${GH_VERSION}_linux_${arch}.tar.gz" \
      | tar -xz -C /tmp && mv /tmp/gh_${GH_VERSION}_linux_${arch}/bin/gh /usr/local/bin/gh; \
    curl -fsSL "https://github.com/gitleaks/gitleaks/releases/download/v${GITLEAKS_VERSION}/gitleaks_${GITLEAKS_VERSION}_linux_${gl_arch}.tar.gz" \
      | tar -xz -C /usr/local/bin gitleaks; \
    gh --version; gitleaks version
RUN npm install -g @anthropic-ai/claude-code@${CLAUDE_CODE_VERSION} && claude --version
COPY worker/requirements.txt /tmp/req.txt
RUN pip3 install --no-cache-dir --break-system-packages -r /tmp/req.txt
WORKDIR /opt/factory
COPY lib/factory_lib /opt/factory/lib/factory_lib
COPY worker/factory_worker /opt/factory/worker/factory_worker
# the "node" user (uid 1000) already exists in the node image
USER node
ENV HOME=/home/node PYTHONPATH=/opt/factory/worker:/opt/factory/lib
WORKDIR /home/node
ENTRYPOINT ["python3", "-m", "factory_worker.entrypoint"]
