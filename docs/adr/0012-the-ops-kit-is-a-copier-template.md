# The ops kit is a copier template

Every company runs the same server tooling next to its Hub: the app justfiles, the compose files for Postgres, Chatwoot, ERPNext and the Cloudflare tunnel, the secrets scripts, the brand reader and the ssh deploy. The first company carried all of it, with its own name written into every Docker name. Hub Core now ships it as a copier template (`copier.yml`, `template/`), versioned by the same release tag as the packages and the files images, so one pin moves everything.

The company's repo gets two kinds of files. `hub/` is Hub Core's: copier rewrites it on every upgrade, and a drift check fails the company's build when a file there differs from the template at the pinned tag. The starter files (the justfiles, `brand/`, the compose override files, the company's secrets example, the CI workflow, the Dockerfiles) are written once and are the company's from then on. Every Docker name comes from one answer, `STACK_NAME`, so the first company keeps its volumes and networks by answering its old prefix.

We chose this over a git submodule, because the server deploy ships committed files with `git archive`, which leaves a submodule empty, and because `just import` needs the files on disk. We chose it over published base images for Postgres, Chatwoot and ERPNext, because a base image freezes the company's app list; those stay stock images plus files. The cost is that the company must never edit `hub/`, and copier needs read access to this repo.

This amends ADR 0001: Hub Core is still a library for the Hub itself, and it also owns the tooling that runs the stack around it.
