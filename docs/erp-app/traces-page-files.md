# The Traces page: files and bucket rule

What [the Traces page](traces-page.md) needs besides its own script: DuckDB's engine and add-ons and Perspective's
viewer, built next to it, and a CORS rule on the bucket, so the browser may download a day file.

## DuckDB's files

`bench build` builds the page and runs `frontend/src/pages/traces/assets.mjs`, which puts next to the page's script
(`public/frontend/traces/duckdb/`):

- DuckDB-WASM's two engines and their workers, from the pinned `@duckdb/duckdb-wasm` npm package (about 77 MB on disk;
  the browser loads one engine, once, and caches it).
- The `parquet` and `json` add-ons of the same DuckDB version. They are kept in the repo
  (`frontend/src/pages/traces/duckdb-ext/`), so the build needs no outside host, even if `extensions.duckdb.org`
  goes away. The build checks each SHA-256 and fails on a mismatch. The page points DuckDB at them
  (`custom_extension_repository`), so the browser calls no third party.

When the npm package changes version, follow the steps in the header of `assets.mjs`.

## Perspective's file

`assets.mjs` also puts Perspective's viewer, `perspective-viewer.wasm` (2.09 MB, already compressed), from the pinned
`@perspective-dev/viewer` npm package, in `public/frontend/traces/perspective/`. The page loads it once, when it first
opens. Perspective's engine (`perspective-server.wasm`) is not needed: Perspective runs on the page's DuckDB.

## The bucket's CORS rule

The browser downloads a day file straight from the bucket, from the ERP's page, so the bucket must allow the ERP's
origin. It needs one CORS rule, set once on the bucket that S3 Integration Settings names ([S3](s3.md)). Hub Core does
not set it.

| Field | Value |
| --- | --- |
| Allowed origin | The ERP's own origin, such as `https://erp.example.com` |
| Allowed method | `GET` (Backblaze B2: the operation `s3_get`) |
| Allowed headers | None needed |
| Max age | 3600 seconds |

The page sends a plain GET with no credentials and no range, never a HEAD. On Backblaze B2, set the rule through the S3
API (`PutBucketCors`) or through B2's own API (`b2_update_bucket`), not both: a rule set through B2's own API cannot
be changed through the S3 API.

If the site's pages ever get a fuller Content Security Policy, it must allow `script-src 'wasm-unsafe-eval'`,
`worker-src 'self' blob:`, and the bucket's endpoint in `connect-src`.
