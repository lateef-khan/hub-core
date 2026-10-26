# The Hub terminal: Open Terminal (https://github.com/open-webui/open-terminal), with the Hub's
# pinned Python packages, its rules (AGENTS.md) and skills, and a nightly clean. It runs as one
# container that Open WebUI's admin agent uses to make Excel files and chart reports. Read README.md.
# The release workflow pushes it as ghcr.io/lateef-khan/hub-terminal:<version>.
#
# Build (from the repository root):
#   docker build -f terminal-image/Dockerfile -t ghcr.io/lateef-khan/hub-terminal:<version> terminal-image
FROM ghcr.io/astral-sh/uv:0.13.5 AS uv

FROM ghcr.io/open-webui/open-terminal:0.14.5-slim

ARG VERSION=dev

# source links the package to this repository, so the release workflow's own token may push it.
LABEL org.opencontainers.image.source="https://github.com/lateef-khan/hub-core" \
      org.opencontainers.image.title="hub-terminal" \
      org.opencontainers.image.description="Open Terminal with the Hub's pinned Python packages, rules and nightly clean, for the admin agent." \
      org.opencontainers.image.version="${VERSION}"

# The real uv sits out of the path: bin/uv is the `uv` the agent runs, and calls this one.
COPY --from=uv /uv /usr/local/lib/hub-terminal/uv

# The base packages go in a folder only root can write, so the agent cannot change them. Open
# Terminal's own packages stay in /usr/local, apart from these.
COPY requirements.txt /opt/hub-terminal/requirements.txt
RUN /usr/local/lib/hub-terminal/uv venv --python /usr/local/bin/python /opt/hub-python \
    && /usr/local/lib/hub-terminal/uv pip install --python /opt/hub-python/bin/python \
        --compile-bytecode --no-cache -r /opt/hub-terminal/requirements.txt

COPY AGENTS.md /opt/hub-terminal/AGENTS.md
COPY skills /opt/hub-terminal/skills
COPY bin/uv /usr/local/bin/uv
COPY bin/hub-terminal-entrypoint bin/hub-terminal-nightly /usr/local/lib/hub-terminal/

# uv keeps its cache and the temporary environments of `uv run --with` in the scratch folder, which
# the nightly clean empties. It never downloads a Python of its own.
ENV PATH="/opt/hub-python/bin:${PATH}" \
    UV_CACHE_DIR=/home/user/scratch/.uv-cache \
    UV_PYTHON=/opt/hub-python/bin/python \
    UV_PYTHON_DOWNLOADS=never \
    MPLBACKEND=Agg \
    MPLCONFIGDIR=/home/user/scratch/.matplotlib

# Open Terminal in single-user mode takes the folder it starts in as the user's home, which is
# where Open WebUI reads AGENTS.md and the skills. The base image starts in /app, which the user
# cannot write.
WORKDIR /home/user

ENTRYPOINT ["/usr/bin/tini", "--", "/usr/local/lib/hub-terminal/hub-terminal-entrypoint"]
CMD ["run"]
