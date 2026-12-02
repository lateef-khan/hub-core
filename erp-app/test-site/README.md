# ERP test sites

A worker who checks an ERP change live needs a site of their own: their branch's code, and
their test's database changes, must not touch anyone else's. Making one from nothing takes 15-45
minutes, and several at once overload the machine.

This tool makes the slow part once. `snapshot` builds a **starter snapshot**: the framework and the ERP at the
versions Hub Core pins, a site with the setup wizard done on neutral sample data, and nothing else.
`start` then **copies** that snapshot into a new site that is the worker's alone, installs the
worker's apps on it and migrates. That takes a few minutes.

```
test-site.sh snapshot [--force]      build the starter snapshot (once per ERP and framework version)
test-site.sh start <name> [app...]   a new, separate site from the snapshot
test-site.sh bench <name> <args...>  run `bench --site erp <args>` in that site
test-site.sh stop <name>             delete that site
test-site.sh tunnel <name>           reopen the tunnel to a site on another machine
```

Needs docker with compose, jq, tar and gzip.

## Start and stop a site

```
erp-app/test-site/test-site.sh start mybranch erp-app/hub_erp
erp-app/test-site/test-site.sh bench mybranch list-apps
erp-app/test-site/test-site.sh stop mybranch
```

- `<name>` is 2 to 20 characters: a letter, then lower-case letters and digits. Use something that
  is yours alone, such as the branch or task name. `start` stops with a message if Docker already
  has a container, volume, network or image whose name begins with it.
- Each `app` is the folder of a framework app, the one that holds `<app>/hooks.py`: `erp-app/hub_erp`,
  or a company's own app folder. The apps are installed in the order given. The ERP
  itself is always installed. Webshop and Payments are in the snapshot's code (they are in the ops kit's
  `apps.json`), and `hub_erp` installs them, since it requires `webshop`.
- `start` builds an image from the snapshot's code plus your folders (`pip install -e`, which also installs the
  app's own Python packages, such as the ones an app like `payments` needs; npm packages without the test tools, the framework's asset build for
  es2020 like the company image, which also runs hub_erp's `npm run build` for its framework UI kit pages), copies the snapshot's database and sites folder into volumes of its own,
  starts the containers, runs `bench install-app` for each app, then `bench migrate`. It prints the
  URL, the user and password (`Administrator` / `admin`), and the bench command.
- `start` also installs `tesseract-ocr` in the site image (`site.Dockerfile`, as the company image does), which hub_erp's
  Exploded View import needs to read callout numbers. It is in that file and not in `starter.Dockerfile`, so it does not
  change the snapshot's name.
- Everything is named after `<name>`: the containers `<name>-db-1`, `<name>-backend-1` and so on,
  the volumes `<name>_db`, `<name>_sites` and `<name>_logs`, the network `<name>_default`, and the
  image `hubcore-site-<name>:local`. All carry the label `com.hubcore.test-site=<name>`.
- `stop <name>` deletes exactly the things with that label and nothing else. Run it when the work is
  done: a site keeps its volumes and about 10 containers until then. If `start` fails, it leaves the
  site as it is so you can read `docker logs <name>-backend-1`; `stop` removes it.
- The site is `erp`. The web port is chosen by Docker and bound to `127.0.0.1` only. The passwords
  (database `hubcore-test`, Administrator `admin`) are throwaway ones.
- There is no scheduler container. Run a scheduled job yourself:
  `test-site.sh bench <name> execute <dotted.path>`.
- The company, `Test Company` in the United States (USD), is neutral sample data. The setup wizard
  has already run, so `hub_erp`'s own wizard step does nothing; change the Company or System Settings
  in the ERP if a check needs other values. Fiscal Years cover the three years before and the five
  after the year the snapshot was built.

## Run the sites on another machine

Set `TEST_SITE_DOCKER_HOST` to `ssh://<host>` (a name from `~/.ssh/config` works) and this script's
Docker commands run on that machine: `export TEST_SITE_DOCKER_HOST=ssh://build-box`. Empty or unset, they run here.
To set it for a machine once, put the same `ssh://<host>` line in `~/.config/hub-core-test-site/docker-host` (under `$XDG_CONFIG_HOME` if set); it is used only when the variable is unset, so `TEST_SITE_DOCKER_HOST=` forces local.
The images, containers and volumes live there, and the snapshot files stay here. `start` opens an ssh tunnel, so
`http://127.0.0.1:<port>` works here as before; `stop` closes it. If the shell that ran `start` is gone, `tunnel <name>` opens it again.

## When to rebuild the snapshot

The snapshot's name holds the versions it was built from, for example
`frappe-v16.54.0_erpnext-v16.50.0_crm-v1.87.0_f7285f01`. The pins come from Hub Core's ops kit
(`template/`: `apps.json`, `FRAPPE_BRANCH` and the frappe_docker commit in `hub/erpnext/build.sh`,
the S3 app commit in the erpnext app's `image/Dockerfile` in `template/`, and the MariaDB image), plus this folder's
`starter.Dockerfile`, `compose.build.yaml` and `neutral_setup.py`. When any of them changes,
the name changes: `start` says there is no snapshot for the new versions, and you run `snapshot`
once. Nothing else needs a rebuild. Build it again with `snapshot --force` only if it is damaged.

To use other pins (a company whose ERP differs), set `TEST_SITE_APPS_JSON` to its `apps.json`
and `TEST_SITE_FRAPPE_BRANCH` to its framework tag.

An old snapshot is not deleted. To free the disk, delete its folder under the snapshot folder and its
images (`docker image rm hubcore-erp-starter:<name> hubcore-erp-starter-base:<name>`).

## What `snapshot` does

1. Builds `hubcore-erp-starter:<name>` from the pinned frappe_docker commit (the framework and the apps in
   `apps.json`, from source, without the Docker cache), plus the S3 app. This is most of the time, and
   is skipped when that image exists.
2. In a scratch stack named `hubcore-snapshot-build`, makes the site `erp` with the ERP, and runs
   the framework's setup wizard from code (`neutral_setup.py`).
3. Stops the database, and saves its files and the sites folder as `db.tar.gz` and `sites.tar.gz`
   in `$TEST_SITE_DIR/<name>/` (default `~/.cache/hub-core-test-site/<name>/`). Then deletes the
   scratch stack.

`snapshot` only touches the `hubcore-snapshot-build` stack, the two `hubcore-erp-starter*` images and
that folder. It never touches a container or volume it did not make.

## How long it takes

Measured on the 16-core, 14 GB build machine with other ERP sites running (load 3 to 4):

| Command | Time |
|---|---|
| `snapshot`, once, from nothing | 73 min 42 s (the framework and the ERP source build is most of it) |
| `start <name> erp-app/hub_erp` | 3 min 35 s |

## Files

| File | What it is |
|---|---|
| `test-site.sh` | The commands |
| `compose.build.yaml`, `starter.Dockerfile` | Build the starter image |
| `neutral_setup.py` | The setup wizard and the Fiscal Years |
| `compose.yaml` | One test site's containers, volumes and network |
| `site.Dockerfile` | One test site's image: the starter plus your apps |
