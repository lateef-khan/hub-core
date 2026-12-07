# The job queue Redis must save to disk

Hub Core keeps the to-do list of its merged jobs (see [Merged jobs](merged-jobs.md)) in the job queue Redis
(`redis_queue` in `common_site_config.json`), not in the cache Redis, which drops old keys. A list that is lost when
Redis restarts is not made again by itself. The ops kit's production file sets `--appendonly yes` on `redis-queue`, with a
volume, `--maxmemory 512mb` and `--maxmemory-policy noeviction`. A company that builds its own compose file needs the
same three things for `redis-queue`.
