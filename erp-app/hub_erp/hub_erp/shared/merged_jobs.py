# License: MIT
"""A merged job: a background job that many requests share. A request that comes while it waits or runs joins it.

A caller says "run this job for these keys" (`run_soon`) and does not handle bursts itself. The framework refuses new jobs
once 500 wait (`QueueOverloaded`), so one job per request fails in a burst. Here the keys go on a list in the job queue
Redis (`redis-queue`, which saves to disk on a production site; the cache Redis drops old keys), and at most 2 jobs of
a kind exist: 1 running and 1 waiting.

- A request adds its keys after the save commits (`frappe.db.after_commit`, as the ERP does), so a save that rolls back
  adds nothing. The asks of one save are gathered and added at once, so a document of many lines makes one push. Then it
  queues a job, unless a copy of the job is waiting. A copy that only runs does not count: it may
  have looked at the list already, so one more job is queued to take the new keys.
- The job takes the list 200 keys at a time and works each key with the function the caller named, `work(key, notes)`.
  `notes` are all the notes the requests gave for that key, kept on a list of the key's own, so a key asked for in many
  requests is worked once with every note. A note that comes while its key is worked stays for the next pass. The work of
  a key is saved, and the key and the notes it was given leave their lists, only after the work is done, so a job that
  dies leaves its keys for the next job.
- A key that fails is not tried again in the same run. It waits, on a sorted set of its job scored by the time its
  next try is due, 1, 5 and then 30 minutes, and the scheduler's every-minute event (`move_due_keys`) puts it back on the
  list and starts the job the usual way. After 4 tries in all it goes to the Error Log. A key whose work raises
  `TryLater` waits the time it names and spends no try (the services it needs are known to be down).
- Two jobs of a kind never work at once: a job that finds another running (in RQ's own job state) leaves, and that one
  looks at the list again before it ends.
- A job whose worker was killed hands the turn back and starts the job again for the keys left (`on_job_failed`, the
  job's `on_failure`, which RQ calls from its cleanup of abandoned jobs). A job that fails in an ordinary way fails once
  and stops: its keys stay on the list for the next request, so a failure that does not go away does not loop.

There is no catch-up if Redis is wiped. The caller's own button or screen does the work again.

Built on `frappe.enqueue`: no new queue and no new worker.
"""

import time
import uuid
from collections import Counter
from collections.abc import Iterable

import frappe
from frappe.utils.background_jobs import get_job, get_queue_args, get_redis_conn, truncate_failed_registry
from rq.exceptions import AbandonedJobError

from hub_erp.shared.types.try_later import TryLater

PIECE = 200
# The waits before the 2nd, 3rd and 4th try of a key that failed. RQ's own delayed jobs never run on the framework's workers
# (they start no RQ scheduler), so the waiting keys are moved by the framework's scheduler, every minute.
WAITS_SECONDS = (60, 5 * 60, 30 * 60)
TRIES = len(WAITS_SECONDS) + 1
# One job runs this long at most. It stops starting new pieces at RUN_SECONDS and hands the rest to a new job.
TIMEOUT_SECONDS = 3600
RUN_SECONDS = 3000
RUNNER = "hub_erp.shared.merged_jobs.run_pieces"
SYSTEM_USER = "Administrator"
# Where `run_soon` gathers the asks of the current save, on `frappe.local`.
ASKED = "hub_erp_merged_jobs_asked"

# The Redis names, next to each other under one prefix per site and job.
KEYS = "keys"
NOTES_OF = "notes"
TRIES_OF = "tries"
WAITING = "waiting"
RUNNING = "running"
LATER = "later"
# Per site: the jobs that have keys waiting, and the queue of each.
LATER_QUEUES = "later_queues"

QUEUED = "queued"
STARTED = "started"


def run_soon(job: str, keys: Iterable[str], queue: str, note: str = "") -> None:
	"""Asks for `job`, the dotted name of `work(key: str, notes: list[str])`, to run for `keys` on `queue`.

	`note` goes to `work` with each key. The work is queued after the current save commits.
	"""
	keys = list(dict.fromkeys(keys))
	if not keys:
		return

	asked = getattr(frappe.local, ASKED, None)
	first = asked is None
	if first:
		asked = {}
		setattr(frappe.local, ASKED, asked)

	notes = asked.setdefault((job, queue), {})
	for key in keys:
		notes.setdefault(key, {})[note] = None

	if first:
		frappe.db.after_commit.add(add_and_start)
		frappe.db.after_rollback.add(forget_asked)


def forget_asked() -> None:
	setattr(frappe.local, ASKED, None)


def add_and_start() -> None:
	"""After the commit: adds every key the save asked for, each once with all its notes, and starts each job once."""
	asked = getattr(frappe.local, ASKED)
	forget_asked()
	redis = get_redis_conn()
	for (job, queue), notes in asked.items():
		# The notes go first, so a job that reads a key finds its notes.
		for key, given in notes.items():
			redis.rpush(_notes(job, key), *given)

		redis.rpush(_name(job, KEYS), *notes)
		start_unless_one_waits(redis, job, queue)


def start_unless_one_waits(redis, job: str, queue: str) -> None:
	runner_id = f"merged_job::{job}::{uuid.uuid4().hex}"
	if not redis.set(_name(job, WAITING), runner_id, nx=True, ex=TIMEOUT_SECONDS):
		waiting = _text(redis.get(_name(job, WAITING)))
		if waiting and _status(waiting) == QUEUED:
			return

		# The job that was waiting is gone (it failed, or Redis lost it): put a new one in its place.
		redis.set(_name(job, WAITING), runner_id, ex=TIMEOUT_SECONDS)

	frappe.enqueue(
		RUNNER,
		queue=queue,
		timeout=TIMEOUT_SECONDS,
		job_id=runner_id,
		on_failure=on_job_failed,
		merged_job=job,
		queue_name=queue,
		runner_id=runner_id,
	)


def run_pieces(merged_job: str, queue_name: str, runner_id: str) -> None:
	"""The background job. Works the list, a piece at a time, until it is empty."""
	redis = get_redis_conn()
	if _text(redis.get(_name(merged_job, WAITING))) == runner_id:
		redis.delete(_name(merged_job, WAITING))

	if not take_turn(redis, merged_job, runner_id):
		return

	# Requests of many users share the job, so it runs as the system, not as the user whose request queued it.
	frappe.set_user(SYSTEM_USER)
	try:
		started = time.monotonic()
		work = frappe.get_attr(merged_job)
		while time.monotonic() - started < RUN_SECONDS:
			entries = redis.lrange(_name(merged_job, KEYS), 0, PIECE - 1)
			if not entries:
				break

			work_piece(redis, merged_job, queue_name, work, entries)
	finally:
		release_turn(redis, merged_job, runner_id)

	start_again_if_keys_left(redis, merged_job, queue_name)


def on_job_failed(job, connection, *exc_info) -> None:
	"""The job's `on_failure`: RQ calls it when the job raised, and from its cleanup when the job's worker was killed
	(`AbandonedJobError`). The framework's own `on_failure` runs too, as it does for any job.

	Only for a killed worker does it hand the turn back, since a killed job never did, and start the job again for the
	keys left. It runs outside any site, so it opens the job's own site."""
	if not issubclass(exc_info[0], AbandonedJobError):
		truncate_failed_registry(job, connection, *exc_info)
		return

	queue_args = get_queue_args(job)
	kwargs = queue_args["kwargs"]
	frappe.init(site=queue_args["site"])
	try:
		redis = get_redis_conn()
		release_turn(redis, kwargs["merged_job"], kwargs["runner_id"])
		start_again_if_keys_left(redis, kwargs["merged_job"], kwargs["queue_name"])
	finally:
		truncate_failed_registry(job, connection, *exc_info)
		frappe.destroy()


def move_due_keys() -> None:
	"""Every minute (`scheduler_events`): puts each waiting key whose time is up back on its list, and starts its job."""
	redis = get_redis_conn()
	for job, queue in redis.hgetall(_site_name(LATER_QUEUES)).items():
		job, queue = _text(job), _text(queue)
		due = [_text(key) for key in redis.zrangebyscore(_name(job, LATER), "-inf", time.time())]
		if not due:
			continue

		# Pushed before they leave the set, so a crash in between loses nothing.
		redis.rpush(_name(job, KEYS), *due)
		redis.zrem(_name(job, LATER), *due)
		start_unless_one_waits(redis, job, queue)


def start_again_if_keys_left(redis, job: str, queue: str) -> None:
	# Keys a failed job left, or of a request that came after the last look and found the job still running.
	if redis.llen(_name(job, KEYS)):
		start_unless_one_waits(redis, job, queue)


def take_turn(redis, job: str, runner_id: str) -> bool:
	"""True when no other job of this kind is running. A job that RQ no longer shows as started does not hold the turn."""
	if redis.set(_name(job, RUNNING), runner_id, nx=True):
		return True

	holder = _text(redis.get(_name(job, RUNNING)))
	if holder and _status(holder) == STARTED:
		return False

	redis.set(_name(job, RUNNING), runner_id)
	return True


def release_turn(redis, job: str, runner_id: str) -> None:
	if _text(redis.get(_name(job, RUNNING))) == runner_id:
		redis.delete(_name(job, RUNNING))


def work_piece(redis, job: str, queue: str, work, entries: list[bytes]) -> None:
	for key, copies in Counter(_text(entry) for entry in entries).items():
		read = [_text(note) for note in redis.lrange(_notes(job, key), 0, -1)]
		if not read:
			# An earlier copy of the key took its notes, and its work is done.
			leave_list(redis, job, key, copies)
			continue

		try:
			work(key, [note for note in dict.fromkeys(read) if note])
			frappe.db.commit()
		except TryLater as later:
			frappe.db.rollback()
			wait(redis, job, queue, key, later.seconds)
			leave_list(redis, job, key, copies)
			continue
		except Exception:  # noqa: BLE001 - one failing key must not stop the others; the Error Log gets it
			frappe.db.rollback()
			failed(redis, job, queue, key, len(read), copies, frappe.get_traceback())
			continue

		done(redis, job, key, len(read), copies)


def failed(redis, job: str, queue: str, key: str, read: int, copies: int, traceback: str) -> None:
	tries = redis.hincrby(_name(job, TRIES_OF), key, 1)
	if tries < TRIES:
		wait(redis, job, queue, key, WAITS_SECONDS[tries - 1])
		leave_list(redis, job, key, copies)
		return

	frappe.log_error(title=f"Merged job {job} failed for {key[:60]}", message=f"{key}\n\n{traceback}")
	frappe.db.commit()
	done(redis, job, key, read, copies)


def wait(redis, job: str, queue: str, key: str, seconds: float) -> None:
	"""The key waits `seconds` before its next try. Set before the key leaves the list, so a crash in between loses
	nothing. Its notes stay for the next try."""
	redis.hset(_site_name(LATER_QUEUES), job, queue)
	redis.zadd(_name(job, LATER), {key: time.time() + seconds})


def done(redis, job: str, key: str, read: int, copies: int) -> None:
	"""Takes the notes the work was given, and the copies of the key the piece read. A note that came since stays. A key
	that waited for a next try and was asked for again in the meantime waits no more."""
	redis.ltrim(_notes(job, key), read, -1)
	redis.hdel(_name(job, TRIES_OF), key)
	redis.zrem(_name(job, LATER), key)
	leave_list(redis, job, key, copies)


def leave_list(redis, job: str, key: str, copies: int) -> None:
	"""Takes the copies of the key a piece read. They are its first copies, so a copy added since stays."""
	redis.lrem(_name(job, KEYS), copies, key)


def _status(job_id: str) -> str | None:
	job = get_job(job_id)
	return job.get_status() if job else None


def _site_name(part: str) -> str:
	return f"hub_erp:merged_job:{frappe.local.site}:{part}"


def _name(job: str, part: str) -> str:
	return _site_name(f"{job}:{part}")


def _notes(job: str, key: str) -> str:
	return _name(job, f"{NOTES_OF}:{key}")


def _text(value: bytes | str | None) -> str:
	return value.decode() if isinstance(value, bytes) else (value or "")
