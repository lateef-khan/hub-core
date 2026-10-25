# The hub-agents image: the six programs of the Rust workspace in one image.
# Build from the repository root: docker build -f rust/Dockerfile -t hub-agents .
# cargo-chef (a maintained image) caches the compiled dependencies as their own layer, with no stub files to keep in step with the crates.
FROM lukemathwalker/cargo-chef:latest-rust-1 AS chef
WORKDIR /src

FROM chef AS planner
COPY rust/ .
RUN cargo chef prepare --recipe-path recipe.json

FROM chef AS builder
COPY --from=planner /src/recipe.json recipe.json
# The server and Docker have little free memory: two compile jobs. test-caller (a dev tool of sideband) is left out by naming the six programs.
RUN cargo chef cook --release -j 2 --recipe-path recipe.json
COPY rust/ .
RUN cargo build --release -j 2 --bin glue --bin sideband --bin kb --bin calls --bin desk --bin setup

# The ops kit folder has a template name with braces and spaces; a glob finds it without quoting it.
FROM debian:stable-slim AS python-files
COPY template/hub/ /kit/
RUN mkdir -p /out && cp -r /kit/*open-webui*/tools /kit/*open-webui*/filters /out/

FROM debian:stable-slim
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --system --uid 10001 --no-create-home --shell /usr/sbin/nologin hub
COPY --from=builder /src/target/release/glue /src/target/release/sideband /src/target/release/kb \
     /src/target/release/calls /src/target/release/desk /src/target/release/setup /usr/local/bin/
# Where OPENWEBUI_SETUP_HUB_DIR points for the setup program.
COPY --from=python-files /out/ /opt/hub/open-webui/
USER hub
# No ENTRYPOINT: compose gives each service its program, such as command: ["glue"].
