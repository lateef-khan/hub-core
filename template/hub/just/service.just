# The recipes of an app that runs only in production, from a pinned image: the tunnel, or a
# company app such as an API container. Import it instead of app.just, and set `compose`, the
# whole compose command with its secrets preamble. A company app with its own compose.yaml:
#
#   set allow-duplicate-recipes
#   import '../hub/just/service.just'
#   compose := "../hub/secrets/export.sh prod MYAPP_ .secrets.env && docker compose --file compose.yaml" + override + " --env-file .secrets.env"

import 'app.just'

# Production: start the app and wait until it is healthy.
prod-up: _edge
    {{compose}} up --detach --wait --wait-timeout 300

# Production: pull the pinned image again and restart.
prod-update: _edge
    {{compose}} up --detach --wait --wait-timeout 300 --pull always

# Production: stop the app. Keeps its volumes.
prod-down:
    {{compose}} down

# Production: show the containers.
prod-status:
    {{compose}} ps

# Production: follow the logs.
prod-logs:
    {{compose}} logs --follow --tail=100
