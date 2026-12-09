import '../settings.just'

override := if path_exists(module_directory() / "compose.override.yaml") == "true" { " --file compose.override.yaml" } else { "" }

default:
    @just --list

_edge:
    @docker network inspect "$STACK_NAME-edge" >/dev/null 2>&1 || docker network create "$STACK_NAME-edge"
