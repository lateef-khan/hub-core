# postgres-image: the Hub's PostgreSQL

The stock pgvector image plus pgBackRest, which production uses for backups to S3, and the backup
loop `schedule.sh`. It has no company input, so the release workflow pushes it as
`ghcr.io/lateef-khan/hub-postgres:<version>`, and compose runs it as the `postgres` service and the
`backup` service of the production file (`hub/postgres/compose*.yaml`). A company's CI and server
only pull it, at the Hub Core release in `.copier-answers.yml`.

To try a change to this folder in a stack, run `HUB_CORE_LOCAL=1 just postgres up` next to a Hub Core
checkout: it builds this folder as the same image name, with no login.

The base image is pinned to an exact pgvector version on Debian 12 (bookworm). The floating `pg16` tag
moves to new Debian releases, and a new glibc under a running database can change text sort order and
break its indexes. Move to a new Debian release only with a plan to reindex. A new pgvector or Postgres
minor version on bookworm is a normal change of the tag.

pgBackRest is pinned in the Dockerfile, because the PGDG repository drops old versions. A failed
build there means a new release: read its notes, then change the version. `ca-certificates` is
installed with it, because it is only a recommend of pgBackRest, and without it pgBackRest cannot
verify the S3 host's HTTPS certificate.
