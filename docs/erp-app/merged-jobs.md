# Merged jobs

`shared/merged_jobs.py`. A **merged job** is a background job that many requests share. A request that comes while the job
waits or runs joins it. A caller says `run_soon(job, keys, queue, note="")` and does not handle bursts itself.

Why: the framework refuses new jobs once 500 wait (`QueueOverloaded`, `MAX_QUEUED_JOBS`), so one job per request fails in a burst,
such as the import of many stock documents.

How it works, on top of `frappe.enqueue` (no new queue and no new worker):

- **The list.** The keys go on a list in the job queue Redis (`redis-queue`), not the cache Redis. A request adds its keys
  after its save commits (`frappe.db.after_commit`, as the ERP does), so a save that rolls back adds nothing. The
  asks of one save are gathered and added at once: a document of many lines makes one callback, one push of its keys and
  one job.
- **At most 2 jobs of a kind**, 1 running and 1 waiting. A request queues a job only when no copy of it waits. A copy that
  only runs does not count, so a request that comes while it runs is not missed: one more job takes it. The job starts at
  once; it does not wait.
- **In pieces.** The job reads the list 200 keys at a time and calls `work(key, notes)` for each key. `notes` are all the
  notes the requests gave for that key, kept on a list of the key's own, so a key asked for in many requests is worked once
  with every note (auto reserve gives the stock document, so the order comment names every receipt of the run). The work of
  a key is committed, and then the key and the notes it was given leave their lists. A note that comes while its key is
  worked stays, and the key is worked again for it.
- **Crash safe.** A key leaves the list only after its work is done. A job that dies leaves its keys for the next job.
- **Retry, later.** A key that fails is not tried again in the same run. It waits 1, 5 and then 30 minutes, on a sorted set of
  its job in the job queue Redis scored by the time its next try is due (as Sidekiq's retry set does). The framework's scheduler
  runs `move_due_keys` every minute: it puts each key whose time is up back on the list and starts the job the usual way, so
  the rule of 1 running and 1 waiting holds. After 4 tries in all the key goes to the Error Log and leaves the list. Its
  notes stay until its work is done, and a key asked for again while it waits is worked at once, with every note.
- **Try later.** A work that cannot be done now for a reason that is not the key's own (address geocoding while every
  address service is down) raises `TryLater(seconds)`: the key waits that long and spends no try.
- **Why not RQ's retry.** RQ's `Retry(interval=...)`, `enqueue_in` and `enqueue_at` put a job on RQ's scheduled registry,
  which only RQ's scheduler moves to the queue. The framework version 16 starts every worker with `with_scheduler=False`, so no worker
  runs it and such a job never runs. One RQ job per key would also break the 1 running and 1 waiting rule.
- **One at a time.** Two jobs of a kind never work at once: a job that finds another running (as RQ shows it) leaves, and
  that one looks at the list again before it ends. A job stops after 50 minutes and hands the rest to a new job.
- **A killed job.** The job is queued with an `on_failure` callback. When its worker is killed (a restart), RQ's cleanup of
  abandoned jobs calls it, and it hands the turn back and starts the job again for the keys left, with no new request.
  This waits for that cleanup: the job's heartbeat runs out after about 90 seconds, and a worker of that queue cleans up
  every 10 minutes. RQ calls no callback when only the work horse (the process a worker forks for each job) is killed,
  for example by the out-of-memory killer: then the next request of that kind starts the job again.
- **A failed job.** A job that fails in an ordinary way (it raised, for example because the database is down) fails once
  and stops. Its keys stay on the list, and the next request of that kind starts the job again. So a failure that does not
  go away does not loop. A key whose own work fails gets 4 tries and then goes to the Error Log (see Retry, later).
- The job runs as Administrator.

Users: address points ([Maps](maps.md#geocoding-geolocationgeocoding)), automatic reserve ([Ship queue](ship-queue.md)), item picture thumbnails ([Item Explorer](item-explorer.md)),
contractor offers ([Service: contractors](service/contractors.md)), and partner sends
([Fulfillment points](fulfillment-points.md#sending-work-to-a-partner)), whose own scheduled job also picks up a call
(an Integration Request) left Queued for 10 minutes.

A waiting key moves only while the site's scheduler runs (`bench enable-scheduler`); with it off, keys wait.

If the job queue Redis loses its list there is no catch-up and no sweep. Staff press **Reserve stock**, add the picture
again, or book the visit from Needs a Person. That is why the job queue Redis must save to disk (see
[Install](install.md#the-job-queue-redis-must-save-to-disk)).
