export HUB_CORE_VERSION := shell('sed -n "s/^_commit: v//p" "$1"', module_directory() / "../.copier-answers.yml")

export HUB_CORE_SOURCE := if env("HUB_CORE_LOCAL", "") == "" { "registry" } else { "local" }
hub_core_root := env("HUB_CORE_ROOT", module_directory() / "../../hub-core")
export HUB_CORE_CHATWOOT_DIR := if HUB_CORE_SOURCE == "local" { hub_core_root / "chatwoot-image" } else { "" }
export HUB_CORE_ERP_DIR := if HUB_CORE_SOURCE == "local" { hub_core_root / "erp-app" } else { "" }
export HUB_CORE_AGNO_DIR := if HUB_CORE_SOURCE == "local" { hub_core_root / "agno-image" } else { "" }
