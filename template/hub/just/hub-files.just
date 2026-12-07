# What an app that uses a Hub Core image or Hub Core's files needs: the Chatwoot image copies them from
# ghcr.io/lateef-khan/hub-chatwoot, the ERP image from ghcr.io/lateef-khan/hub-erp. Both are
# files-only images. hub-chatwoot is tagged with the Hub Core release, hub-erp with the hub_erp release
# (HUB_ERP_VERSION). The company's Dockerfile takes the version and the source as build arguments,
# which Hub Core's build scripts pass in. The Postgres app
# runs ghcr.io/lateef-khan/hub-postgres at the same release.

# The one Hub Core pin: _commit in .copier-answers.yml, without its "v". `copier update` writes it.
export HUB_CORE_VERSION := shell('sed -n "s/^_commit: v//p" "$1"', module_directory() / "../.copier-answers.yml")

# The hub_erp release the ERP image copies. Each Hub Core release ships the hub_erp at its own version,
# so it is the Hub Core pin.
export HUB_ERP_VERSION := HUB_CORE_VERSION

# registry, or local with HUB_CORE_LOCAL=1: the build then reads the Hub Core checkout next to this
# repo (HUB_CORE_ROOT names another one) and needs no login.
export HUB_CORE_SOURCE := if env("HUB_CORE_LOCAL", "") == "" { "registry" } else { "local" }
hub_core_root := env("HUB_CORE_ROOT", module_directory() / "../../hub-core")
export HUB_CORE_CHATWOOT_DIR := if HUB_CORE_SOURCE == "local" { hub_core_root / "chatwoot-image" } else { "" }
hub_erp_dir := hub_core_root / "erp-app"
export HUB_CORE_ERP_DIR := if HUB_CORE_SOURCE == "local" { hub_erp_dir } else { "" }
