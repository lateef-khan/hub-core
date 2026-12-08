# Secrets: the Postgres server

The keys of the `postgres` app: one server for every app with a database (`postgres/databases.tsv`). Compose
passes each key to the container under the name after `POSTGRES_SERVER_`. Labels are in [index.md](index.md).

## Superuser

The apps use their own roles, from their database URLs.

- `POSTGRES_SERVER_SUPERUSER_PASSWORD`: Generated in prod. Dev: empty for "postgres".

## Backups

pgBackRest to an S3 bucket. Prod only. Leave `POSTGRES_SERVER_S3_ENDPOINT` empty to turn backups off.
Backblaze B2: the endpoint is the bucket's S3 host without https://, such as
`s3.us-west-004.backblazeb2.com`, and the region is its middle part, such as `us-west-004`. (The other apps'
endpoints do take https://.) The key needs read and write on this one bucket.

- `POSTGRES_SERVER_S3_ENDPOINT`, `POSTGRES_SERVER_S3_BUCKET`, `POSTGRES_SERVER_S3_REGION`,
  `POSTGRES_SERVER_S3_KEY`, `POSTGRES_SERVER_S3_KEY_SECRET`: You fill.
- `POSTGRES_SERVER_BACKUP_CIPHER_PASS`: Generated in prod. Encrypts every backup. Keep a copy outside the
  server: without it, no backup can be restored. Never change it; the backups already made keep the old one.
