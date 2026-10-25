#!/usr/bin/env bash
# Prints `--profile terminal` when the Hub terminal is on, which is when .secrets.env (written by
# env.sh, from OPENWEBUI_TERMINAL_ENABLED and OPENWEBUI_TERMINAL_API_KEY in secrets/<env>.env) has
# TERMINAL_ENABLED=true and a TERMINAL_API_KEY. Prints nothing otherwise, and then compose leaves
# the open-terminal service out of every command. The justfile calls it after env.sh has written the
# file, with the app's folder as the current folder.
#
#   hub/open-webui/terminal-profile.sh
set -euo pipefail

file=.secrets.env
[ -f "$file" ] || exit 0
enabled="$(grep -m1 '^TERMINAL_ENABLED=' "$file" | cut -d= -f2- || true)"
key="$(grep -m1 '^TERMINAL_API_KEY=' "$file" | cut -d= -f2- || true)"
if [ "$enabled" = true ] && [ -n "$key" ]; then
    echo --profile terminal
fi
