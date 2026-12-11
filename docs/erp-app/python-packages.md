# Python packages in the ERP image

Where each Python package version of the ERP image lives, how the image installs the apps, and how to add or drop an
override.

## Where the versions live

Each version has one home:

- **The framework image.** frappe_docker builds the framework and the apps of `erpnext/apps.json` at the ops kit's
  pins (`FRAPPE_BRANCH` in `hub/erpnext/build.sh`). Their packages are what that build installs.
- **Each app's own list.** `hub_erp`'s packages are in `erp-app/hub_erp/pyproject.toml`. A company app's packages
  are in its own `pyproject.toml`. The S3 app's are in its own `pyproject.toml`, at the commit the company
  Dockerfile pins.
- **The override list.** `hub/erpnext/package-overrides.toml` in the ops kit (`template/hub/*erpnext*/` in Hub Core)
  names each package that may break the framework image's version rules, with the reason. It holds no version:
  - when an app pins the package with `==`, the image takes that version;
  - when no app pins it, the image keeps the version the framework image has, whatever an app asks for.

No Dockerfile names a package version, and no app is installed with `--no-deps`.

The list today:

| Package | Version | Why |
| --- | --- | --- |
| `duckdb` | 2.0.1, `hub_erp`'s pin | The framework pins `~=1.4.3`. `hub_erp`'s nightly Traces ship writes each day's Parquet file with it ([Traces shipping](traces-shipping.md)), and production already runs the framework on 2.0.1 |
| `python-dateutil` | the framework image's: 4.0.0 when it has `holidays` 0.110 or later | `holidays` 0.110 needs 4, so a framework image built with it has 4.0.0, over the framework's own `~=2.9`. The S3 app's `boto3` brings `botocore`, which asks for `<3`. A framework image with an older `holidays` has 2.9.0.post0 and does not need the override |

## The recipe

`hub/erpnext/install_apps.py` installs the apps, in one step of the company's `erpnext/image/Dockerfile`
([Install it in the ERP image](install.md)):

```dockerfile
RUN --mount=type=bind,from=hub-erpnext,target=/opt/hub-erpnext \
    ./env/bin/python /opt/hub-erpnext/install_apps.py apps/erpnext_s3_integration apps/hub_erp apps/acme_custom
```

1. It reads the override list, and each app's `pyproject.toml` for the overrides' pins.
2. It runs `uv pip install --editable` for every app, with each package already in the image as a constraint at its
   version, and each override as a uv `--override` at its version.
3. It checks the result. Any of these stops the build, with one line for each:
   - a package of the framework image that changed version, unless it is on the override list;
   - an override that is not at its version;
   - a requirement that the install broke, unless it is on an overridden package. A clash that the framework image
     already had (its own `python-dateutil` pin) does not count;
   - an override with no reason, or one that no app pins and the image does not have.

When the build passes, it prints each override it used, its version and its reason. An override that every
installed package allows does not stop the build: the image does not need it, so the build skips it and says
nothing. A company's framework image can be older or newer than Hub Core's, so one override list fits them all.

## Add or drop an override

**Add one** when the build stops because an app's pin clashes with the framework image:

1. First try to fit the app's pin to the framework's range. Add an override only when the app needs the newer
   version.
2. Add the package to `template/hub/*erpnext*/package-overrides.toml` in Hub Core, with its reason:

   ```toml
   [duckdb]
   reason = "What needs the version, and where (a file or a doc)."
   ```

3. Add a test to `tests/framework-packages/` that runs the framework's own code that uses the package, as
   `test_duckdb.py` does for duckdb. The `framework-packages` CI job runs it on the override's version
   ([CI](../ci/index.md)).

**Drop one** when the framework allows the version. Hub Core's CI runs the recipe with `--fail-unneeded`, so there
it stops with "Every installed package allows `<package>` `<version>` now", and a framework bump in Hub Core fails
its CI until the line is deleted. Delete the line and its test.
Nothing else changes.

A company takes a change to the list with `just hub-core-bump <version>`, like every file of the ops kit.

## The CI check

The `framework-packages` job builds the same set in a virtual environment, from the ops kit's pins
(`tests/framework-packages/bench-env.sh`). It installs the framework, then each app of `apps.json`, one by one as the
framework image's build does, then runs the recipe on the S3 app and `hub_erp`, with `--fail-unneeded`. Then it
runs:

- `test_install_apps.py`: the recipe's checks, on the package sets of a real build;
- `test_duckdb.py`: the framework's own DuckDB code (the DuckDB Sync of a DocType, "Sync In Batches", and the read
  back) on the override's duckdb. It runs with no database: the field list and the rows are the test's.

The framework's `mysqlclient` is left out of that environment: it needs the MariaDB C library to build, and no test
connects to a database.
