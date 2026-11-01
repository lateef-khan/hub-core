# postgres-image: the Hub's PostgreSQL

The stock pgvector image plus pgBackRest, which production uses for backups to S3, and the backup
loop `schedule.sh`. It has no company input, so the release workflow pushes it as
`ghcr.io/lateef-khan/hub-postgres:<version>`, and compose runs it as the `postgres` service and the
`backup` service of the production file (`hub/postgres/compose*.yaml`). A company's CI and server
only pull it, at the Hub Core release in `.copier-answers.yml`.

To try a change to this folder in a stack, run `HUB_CORE_LOCAL=1 just postgres up` next to a Hub Core
checkout: it builds this folder as the same image name, with no login.

pgBackRest is pinned in the Dockerfile, because the PGDG repository drops old versions. A failed
build there means a new release: read its notes, then change the version.
