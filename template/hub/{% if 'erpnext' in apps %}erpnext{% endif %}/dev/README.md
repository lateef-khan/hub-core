# ERP development

The framework's own VS Code devcontainer, for writing the ERP apps on this machine. It is the framework's
recommended dev setup, copied from [frappe_docker](https://github.com/frappe/frappe_docker)
(`devcontainer-example/` and `development/`).

This is not `just erpnext up`. That one runs the production image. This one runs a development
bench: the source of every app, with developer mode on, and reloads when you save. It is Hub
Core's: the bench it makes under `development/` is ignored, so it never shows up as a change.

## Changes from the framework's copy

- The compose project is `<stack>-erpnext-dev` (`STACK_NAME` in `hub/settings.just`), so it never
  touches `<stack>-erpnext` or `<stack>-erpnext-prod`.
- The bench image is pinned (`frappe/bench:v5.30.0`), not `latest`.
- The company's `erpnext/apps.json` and `erpnext/image/Dockerfile`, and Hub Core's
  `hub/erpnext/build.sh`, are mounted read-only at `/opt/stack/`. The bench is built from
  them, so dev runs the same framework, the ERP and S3 app versions as production.
- The VS Code launch configs are in `development/.vscode/` already, so there is nothing to copy.

## First time

1. Install the VS Code extension **Dev Containers** (`ms-vscode-remote.remote-containers`).
2. Open the folder `hub/erpnext/dev` in VS Code. Run **Dev Containers: Reopen in Container**.
3. In the container's terminal, make the bench and the site `erp.localhost` (10-20 minutes):

   ```bash
   python installer.py \
       --apps-json /opt/stack/apps.json \
       --frappe-branch "$(grep -oP '^FRAPPE_BRANCH="\K[^"]+' /opt/stack/build.sh)" \
       --site-name erp.localhost
   ```

   It installs every app in `apps.json` on the site and turns on developer mode.
4. Add the Solufy S3 app at the commit the production image pins (`ERPNEXT_S3_COMMIT` in
   `erpnext/image/Dockerfile`):

   ```bash
   cd frappe-bench
   s3_commit="$(grep -oP 'ARG ERPNEXT_S3_COMMIT=\K\S+' /opt/stack/Dockerfile)"
   bench get-app https://github.com/Solufy-ERPNext-Apps/erpnext_s3_integration --branch version-16
   git -C apps/erpnext_s3_integration fetch --depth 1 upstream "$s3_commit"
   git -C apps/erpnext_s3_integration checkout "$s3_commit"
   bench --site erp.localhost install-app erpnext_s3_integration
   ```
5. `bench start`.
6. Open http://erp.localhost:8000. User `Administrator`, password `admin`.

## Your own app

Each app is its own git repo inside `development/frappe-bench/apps/`. This repo ignores the whole
bench, so commit and push from the app's folder.

```bash
cd frappe-bench
bench new-app <app_name>                              # a new app, or:
bench get-app git@github.com:<owner>/<app_name>.git   # one that exists
bench --site erp.localhost install-app <app_name>
```

Your `~/.ssh` is mounted in the container, so `git push` works with your own keys.

## The loop

| You change | Do |
| --- | --- |
| Python | Save. `bench start` reloads it |
| JS or CSS | Save. `bench start` runs the watcher and rebuilds it |
| A DocType, in the browser | Save it. Developer mode writes it into the app's files |
| A DocType JSON, by hand | `bench --site erp.localhost migrate` |
| A test | `bench --site erp.localhost run-tests --app <app_name>` |

To step through Python, use the launch config **Honcho + Web debug** in VS Code instead of
`bench start`.

## Ship it

1. Tag the app's commit and push it.
2. Add the app's URL and tag to `erpnext/apps.json`. Add the app to `site_apps` in `erpnext/justfile`.
3. `just erpnext down && just erpnext up` to test the production image locally.
4. `just server deploy erpnext`.

## Start over

Delete `development/frappe-bench` and the dev containers, then run the installer again:

```bash
docker compose --project-name <stack>-erpnext-dev down --volumes
rm -rf development/frappe-bench
```
