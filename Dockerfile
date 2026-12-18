# Matches google-research/ple kit/builder/Dockerfile contract.
# Note: `kit check` builds from kit/builder/Dockerfile and runs submission.yaml's
# `install` and `serve` commands. This Dockerfile is provided for standalone
# local container builds and verification.
FROM debian:bookworm
SHELL ["/bin/bash", "-o", "pipefail", "-c"]

RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates curl git xz-utils build-essential python3 \
 && rm -rf /var/lib/apt/lists/*

ARG UV_VERSION=0.11.23
ARG NODE_VERSION=v22.23.3

RUN mkdir -p /opt/harness/bin /opt/harness/src \
 && curl -LsSf https://astral.sh/uv/${UV_VERSION}/install.sh | env UV_INSTALL_DIR=/opt/harness/bin INSTALLER_NO_MODIFY_PATH=1 sh \
 && curl -fsSL https://nodejs.org/dist/${NODE_VERSION}/node-${NODE_VERSION}-linux-x64.tar.xz | tar -xJ -C /opt/harness \
 && mv /opt/harness/node-${NODE_VERSION}-linux-x64 /opt/harness/node

ENV PATH=/opt/harness/bin:/opt/harness/node/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
    UV_PYTHON_INSTALL_DIR=/opt/harness/python \
    UV_PYTHON_PREFERENCE=only-managed \
    UV_TOOL_DIR=/opt/harness/uv-tools \
    UV_TOOL_BIN_DIR=/opt/harness/bin \
    UV_LINK_MODE=copy \
    UV_CACHE_DIR=/tmp/uv-cache \
    npm_config_cache=/tmp/npm-cache \
    HOME=/tmp/build-home

COPY . /opt/harness/src

RUN uv venv --python 3.12 /opt/harness/venv \
 && uv pip install --python /opt/harness/venv/bin/python /opt/harness/src

ENV PORT=8080
EXPOSE 8080
CMD ["/opt/harness/venv/bin/python", "/opt/harness/src/serve.py"]
