# Secrets: Hub Core's keys

A company's `secrets/<env>.env` holds every key of every app. `just secrets init <env>` writes it from two
example files: the company's `secrets/company.example.env`, then Hub Core's `hub/secrets/hub.example.env`,
which copier writes from `template/hub/secrets/hub.example.env.jinja` with only the keys of the stack's
apps. Never edit `hub/secrets/hub.example.env`. It only names the keys; these pages say what each one is.
`just secrets tidy <env>` rewrites an env file in the example files' order. A company's own keys that `init`
should make go in an `_init-company env:` recipe in its `secrets/justfile`, which replaces Hub Core's empty
one, such as `../hub/secrets/set.sh {{env}} MY_WEBHOOK_SECRET "$(openssl rand -hex 32)"`.

Each key below has one of these labels:

- **You fill**: the operator sets it.
- **Generated**: `just secrets init` makes it (`template/hub/secrets/secrets.just`). "Generated in prod" means
  only for `prod`.
- **Set by** a recipe: that recipe writes it. Do not edit it by hand.
- **Optional**: empty is fine, and the page says what empty means.
- **Default**: the value an empty key takes.

An empty setting takes its local default in dev. Prod has none.

The Hub's own settings (`docs/rust/program.md`, "Shared settings", and the page for each feature in
`docs/rust/`) are in the apps' sections.

## The pages

- [chatwoot.md](chatwoot.md): the desk (`just chatwoot setup`) and Chatwoot's own keys
- [postgres.md](postgres.md): the shared Postgres server and its backups
- [open-webui.md](open-webui.md): Open WebUI and the hub program, their addresses, files, telemetry, the phone,
  the call log and the desk sign-in
- [open-webui-extras.md](open-webui-extras.md): the doc router, the Hub terminal and the Microsoft 365 mail server
- [agno.md](agno.md): Agno's AgentOS
- [erp.md](erp.md): the ERP: address, database, email and files
- [monitoring.md](monitoring.md): server monitoring and the Cloudflare tunnel

## GitHub Packages

One classic personal access token with the one scope `read:packages`. It reads the Hub Core files that the
Chatwoot and ERP image builds copy from ghcr.io, the hub-agents and hub-open-webui images that the Open
WebUI prod recipes pull, and the hub-postgres image. `hub/registry/with-registry.sh` logs in for the build
or pull and out after it. CI has the same key in its repo secrets. The two keys have no app prefix on
purpose: each recipe that needs them reads them under these names. Needed in prod, and in dev unless
`HUB_CORE_LOCAL=1`.

- `HUB_CORE_PACKAGES_USER`: You fill. The GitHub user the token belongs to.
- `HUB_CORE_PACKAGES_TOKEN`: You fill. The token.

## The company's image registry

The login for the host of `image_registry` (`hub/settings.just`), where the company's images are pushed and
pulled. On the server a token that can only read is enough. Leave both empty for a registry that needs no
login. A pull of Hub Core's images uses only the two keys above, and a pull of the company's images only
these, so each token needs only its own packages. The keys have no app prefix on purpose:
`hub/registry/with-registry.sh` reads them under these names.

- `IMAGES_REGISTRY_USER`: Optional. The user the token belongs to.
- `IMAGES_REGISTRY_TOKEN`: Optional. The token.
