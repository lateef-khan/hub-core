# What an app whose image takes Hub Core's files needs: the Chatwoot image copies them from
# ghcr.io/lateef-khan/hub-desk, the ERPNext image from ghcr.io/lateef-khan/hub-erp. Both are
# files-only images, and both are tagged with the Hub Core release. The company's Dockerfile takes
# the version and the source as build arguments, which Hub Core's compose files pass in.

# The one Hub Core pin: HubCoreVersion in Directory.Build.props, the same number as the NuGet and
# npm packages and the copier answers (hub/ci/check-version.sh).
export HUB_CORE_VERSION := shell('grep -oP "<HubCoreVersion>\K[^<]+" "$1"', module_directory() / "../Directory.Build.props")

# registry, or local with HUB_CORE_LOCAL=1: the build then reads the Hub Core checkout next to this
# repo (HUB_CORE_ROOT names another one) and needs no login.
export HUB_CORE_SOURCE := if env("HUB_CORE_LOCAL", "") == "" { "registry" } else { "local" }
hub_core_root := env("HUB_CORE_ROOT", module_directory() / "../../hub-core")
export HUB_CORE_DESK_DIR := if HUB_CORE_SOURCE == "local" { hub_core_root / "desk-image" } else { "" }
export HUB_CORE_ERP_DIR := if HUB_CORE_SOURCE == "local" { hub_core_root / "erp-app" } else { "" }
