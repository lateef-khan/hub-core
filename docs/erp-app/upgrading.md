# Upgrading the ERP app

What a company does by hand when it moves to a version of `hub_erp` that changes data a company already has. `bench migrate`
does the rest. The Rust program has its own page: [Upgrading from the five programs](../rust/upgrading.md).

## The ERP image installs the apps with Hub Core's recipe

Every app in the ERP image is installed by the ops kit's `hub/erpnext/install_apps.py`, with
the packages of its own `pyproject.toml` ([Python packages in the ERP image](python-packages.md)). Copier keeps the
company's `erpnext/image/Dockerfile`, so change it once by hand:

1. Delete every `pip install` line of the apps: the S3 app's, the `pip list --format=freeze` and `-c` lines of
   `hub_erp`, a `--no-deps` line, and any line that names package versions (`"duckdb==2.0.1"`). Keep the S3 app's
   download.
2. After the `COPY` lines of the apps, add the one recipe line, with every app the image adds, the company app last:

   ```dockerfile
   RUN --mount=type=bind,from=hub-erpnext,target=/opt/hub-erpnext \
       ./env/bin/python /opt/hub-erpnext/install_apps.py apps/erpnext_s3_integration apps/hub_erp apps/acme_custom
   ```

3. Move each Python package the company app needs into its own `pyproject.toml`, under `dependencies`.
4. `just erpnext up`. The build stops and names each package whose version breaks the lists. Fit the company app's pin
   to the framework's range, or ask Hub Core for an override.

## The company owns its Agno Dockerfile

A stack with `agno` builds its Agno image from `erpnext/agno/Dockerfile`, the company's own file, no longer from
`hub/erpnext/agno/Dockerfile`. The steps it runs live in the `hub-agno` image's `hub-agno-agents` script
([agno-image/README.md](../../agno-image/README.md#the-build-script)), so the file stays a few lines. Once:

1. `just hub-core-bump <version>`. Copier writes `erpnext/agno/Dockerfile` and deletes `hub/erpnext/agno/Dockerfile`.
   Commit both.
2. From then on copier never rewrites the file. Add the company's own lines to it, and make a Hub Core change to it
   by hand when this page names one. The drift check no longer reads it. The version check does: it names a
   `hub-agno` image at another tag than the pin.

Without the file, the ERP build of a stack with `agno` stops and names it.

## Several issue types on a case

A case (an Issue) has a Table MultiSelect "Issue Type" (`issue_types`) in place of the ERP's single `issue_type`, which is hidden
([Issue types of a case](service/issue-types.md)). `bench migrate` makes the new field, the DocType Case Issue
Type, the two Hub Core reports and the two Property Setters that hide the old field. It does not move what a case already holds.

1. **Move the old types.** A one-time script of the site, run once after `bench migrate`, as for the
   [Issue Type tree](service/issue-types.md#issue-type-tree). It is not code of this app. For each Issue whose
   `issue_type` is not empty, it adds a Case Issue Type row with that type (when the case has none for it) and clears
   `issue_type`. Until it runs, the Hub Core reports do not count those cases, and the Issue list does not find them by type.
   The release's pull request has the script and the command.
2. **Edit what names the old field.** These are a company's own data, so nothing changes them for the company:
   - A Service Level Agreement condition such as `doc.issue_type == "Refund"` becomes
     `"Refund" in [row.issue_type for row in doc.issue_types]`.
   - A saved Report, a saved list filter or a Dashboard Chart on `issue_type` of Issue uses `issue_types` (the type is the
     field `issue_type` of the DocType Case Issue Type).
   - The ERP's Issue Summary and Issue Analytics read the old field and show nothing for a moved case. Use **Issue Summary by
     Issue Type** and **Issue Analytics by Issue Type**.
3. **A caller that writes `issue_type`** (an integration, an AI agent's tool, a script) keeps working: the case's save moves the
   value to `issue_types`. Change it to write `issue_types` at your pace.

## The model key moves to AI Settings

Agno reads the company's model from the ERP's [AI settings](ai-settings.md) page, the only home of the model keys. It
no longer reads `AGNO_MODEL_BASE_URL`, `AGNO_MODEL_API_KEY` and `AGNO_MODEL_ID`, so until these steps run, an Agno
agent that uses `company_model()` fails with "No model server". Open WebUI is not changed.

1. **Write Agno's key.** Run `just erpnext setup <env>`. It writes `AGNO_ERP_SIGNING_KEY` in `secrets/<env>.env`.
2. **Restart Agno with it.** `just erpnext up` in dev, `just erpnext prod-update` in prod.
3. **Move the model.** A System Manager opens AI Settings and adds one row: Address from `AGNO_MODEL_BASE_URL`, API Key
   from `AGNO_MODEL_API_KEY`, Model from `AGNO_MODEL_ID`. Add more rows for fallback servers. Agno reads them within a
   minute.
4. **Delete the old keys.** Take the three `AGNO_MODEL_*` lines out of `secrets/<env>.env`, so the key has one home.
