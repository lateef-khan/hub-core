# License: MIT
"""The seams of a merged job: `run_soon` (a request) and `run_pieces` (the job the framework's worker runs).

Redis is a small in-memory stand-in with the commands the module uses. The framework's queue is a list of the jobs it was asked to
run: a test starts one by calling `run_pieces` with the arguments it was queued with, and fails one by calling the
`on_failure` it was queued with, as RQ does. The framework's scheduler is a test calling `move_due_keys` after moving the clock.

The waits before a failed key's next try are the ones the captain chose: 1, 5 and 30 minutes.
"""

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.shared import merged_jobs as module

WORK = "app.work"
QUEUE = "long"


class FakeRedis:
	def __init__(self):
		self.values = {}
		self.lists = {}
		self.hashes = {}
		self.sorted = {}
		self.dead = False
		self.longest_read = 0
		self.pushes = {}

	def __getattribute__(self, name):
		# A worker that was killed sends nothing more to Redis.
		if not name.startswith("_") and object.__getattribute__(self, "dead"):
			return lambda *args, **kwargs: None
		return object.__getattribute__(self, name)

	def rpush(self, name, *items):
		self.pushes[name] = self.pushes.get(name, 0) + 1
		self.lists.setdefault(name, []).extend(item.encode() for item in items)

	def lrange(self, name, start, stop):
		items = self.lists.get(name, [])[start : None if stop == -1 else stop + 1]
		self.longest_read = max(self.longest_read, len(items))
		return list(items)

	def llen(self, name):
		return len(self.lists.get(name, []))

	def lrem(self, name, count, item):
		items = self.lists.get(name, [])
		removed = 0
		for index in range(len(items) - 1, -1, -1) if count < 0 else range(len(items)):
			if removed == count:
				break
			if items[index] == item.encode():
				items[index] = None
				removed += 1
		self.lists[name] = [entry for entry in items if entry is not None]

	def ltrim(self, name, start, stop):
		items = self.lists.get(name, [])
		self.lists[name] = items[start : None if stop == -1 else stop + 1]

	def set(self, name, value, nx=False, ex=None):
		if nx and name in self.values:
			return None
		self.values[name] = value.encode()
		return True

	def get(self, name):
		return self.values.get(name)

	def delete(self, name):
		self.values.pop(name, None)

	def hincrby(self, name, field, amount):
		table = self.hashes.setdefault(name, {})
		table[field] = table.get(field, 0) + amount
		return table[field]

	def hdel(self, name, field):
		self.hashes.get(name, {}).pop(field, None)

	def hset(self, name, field, value):
		self.hashes.setdefault(name, {})[field.encode()] = value.encode()

	def hgetall(self, name):
		return dict(self.hashes.get(name, {}))

	def zadd(self, name, mapping):
		self.sorted.setdefault(name, {}).update({member.encode(): score for member, score in mapping.items()})

	def zrangebyscore(self, name, low, high):
		members = self.sorted.get(name, {})
		return sorted((m for m, score in members.items() if score <= high), key=lambda m: members[m])

	def zrem(self, name, *members):
		for member in members:
			self.sorted.get(name, {}).pop(member.encode(), None)


class Clock:
	"""The wall clock the waits are counted on, moved by the test."""

	def __init__(self):
		self.now = 1_000_000.0

	def time(self):
		return self.now

	def monotonic(self):
		return self.now


class World:
	"""The framework's job queue as the module sees it: the jobs asked for, and the state each is in."""

	def __init__(self):
		self.clock = Clock()
		self.redis = FakeRedis()
		self.asked = []
		self.state = {}
		self.done = []
		self.logged = []
		self.failures = {}
		self.on_work = None

	def enqueue(self, method, queue, timeout, job_id, on_failure, **kwargs):
		assert method == module.RUNNER
		self.asked.append({"queue": queue, "job_id": job_id, "on_failure": on_failure, "kwargs": kwargs})
		self.state[job_id] = "queued"

	def get_job(self, job_id):
		if job_id not in self.state:
			return None
		return mock.Mock(get_status=lambda: self.state[job_id])

	def work(self, key, notes):
		self.done.append((key, notes))
		if self.on_work:
			self.on_work(key)
		if self.failures.get(key, 0) > 0:
			self.failures[key] -= 1
			raise RuntimeError(f"{key} failed")

	def start(self, index=-1):
		"""A worker takes the job asked for at `index` and runs it."""
		asked = self.asked[index]
		self.state[asked["job_id"]] = "started"
		module.run_pieces(**asked["kwargs"])

	def run(self, index=-1):
		"""A worker runs the job asked for at `index` to its end, and marks it finished."""
		job_id = self.asked[index]["job_id"]
		self.start(index)
		self.state[job_id] = "finished"

	def fail(self, index, error):
		"""RQ fails the job asked for at `index`: it calls the job's `on_failure`, then marks it failed. It does this for a
		job that raised, and in its cleanup for a job whose worker was killed."""
		asked = self.asked[index]
		job = mock.Mock(kwargs={"site": "site1", "kwargs": asked["kwargs"]})
		asked["on_failure"](job, self.redis, error, error(), None)
		self.state[asked["job_id"]] = "failed"

	def tick(self, minutes):
		"""`minutes` go by, and the framework's scheduler runs its every-minute event."""
		self.clock.now += minutes * 60
		module.move_due_keys()

	def worked(self):
		return [key for key, _notes in self.done]

	def keys_left(self):
		name = module._name(WORK, module.KEYS)
		return [entry.decode() for entry in self.redis.lists.get(name, [])]


@pytest.fixture
def world():
	world = World()
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "get_redis_conn", return_value=world.redis),
		mock.patch.object(module, "get_job", side_effect=world.get_job),
		mock.patch.object(module, "get_queue_args", side_effect=lambda job: job.kwargs),
		mock.patch.object(module, "truncate_failed_registry") as truncate,
		mock.patch.object(module, "AbandonedJobError", AbandonedJobError),
		mock.patch.object(module, "time", world.clock),
	):
		world.truncate = truncate
		frappe.local = SimpleNamespace(site="site1")
		frappe.db.after_commit.add.side_effect = lambda callback: callback()
		frappe.enqueue.side_effect = world.enqueue
		frappe.get_attr.return_value = world.work
		frappe.get_traceback.return_value = "the traceback"
		frappe.log_error.side_effect = lambda **fields: world.logged.append(fields)
		world.frappe = frappe
		yield world


def test_a_burst_of_requests_queues_one_job(world):
	for number in range(600):
		module.run_soon(WORK, [f"K{number}"], QUEUE)

	assert len(world.asked) == 1
	assert world.asked[0]["queue"] == QUEUE
	assert len(world.keys_left()) == 600


def test_the_job_runs_as_the_system_since_many_users_share_it(world):
	module.run_soon(WORK, ["K1"], QUEUE)

	world.run()

	world.frappe.set_user.assert_called_once_with("Administrator")


def test_a_request_while_a_job_runs_queues_one_more_job_and_not_two(world):
	module.run_soon(WORK, ["K1"], QUEUE)
	world.on_work = lambda key: (
		[module.run_soon(WORK, [f"late{n}"], QUEUE) for n in range(50)] if key == "K1" else None
	)

	world.run()

	assert len(world.asked) == 2
	assert world.state[world.asked[0]["job_id"]] == "finished"


def test_a_request_that_comes_while_a_job_runs_is_worked_in_the_end(world):
	module.run_soon(WORK, ["K1"], QUEUE)
	world.on_work = lambda key: module.run_soon(WORK, ["late"], QUEUE) if key == "K1" else None

	world.run()

	assert [key for key, _ in world.done] == ["K1", "late"]
	assert world.keys_left() == []


def test_a_job_that_is_lost_does_not_stop_new_jobs(world):
	module.run_soon(WORK, ["K1"], QUEUE)
	world.state[world.asked[0]["job_id"]] = "failed"

	module.run_soon(WORK, ["K2"], QUEUE)

	assert len(world.asked) == 2


def test_the_same_key_asked_twice_is_worked_once_and_both_notes_are_given(world):
	module.run_soon(WORK, ["K1"], QUEUE, note="PR-1")
	module.run_soon(WORK, ["K1"], QUEUE, note="PR-2")
	module.run_soon(WORK, ["K1"], QUEUE, note="PR-1")

	world.run()

	assert world.done == [("K1", ["PR-1", "PR-2"])]
	assert world.keys_left() == []


def test_a_key_asked_for_in_more_requests_than_a_piece_is_worked_once_with_every_note(world):
	# 600 receipts bring the same part in: more requests for the key than one piece of 200 holds.
	receipts = [f"PR-{number}" for number in range(600)]
	for receipt in receipts:
		module.run_soon(WORK, ["BOLT"], QUEUE, note=receipt)

	world.run()

	assert world.done == [("BOLT", receipts)]
	assert world.keys_left() == []


def test_a_note_that_comes_while_its_key_is_worked_stays_for_the_next_pass(world):
	module.run_soon(WORK, ["K1"], QUEUE, note="PR-1")
	world.on_work = lambda key: (
		module.run_soon(WORK, ["K1"], QUEUE, note="PR-2") if len(world.done) == 1 else None
	)

	world.run()

	assert world.done == [("K1", ["PR-1"]), ("K1", ["PR-2"])]
	assert world.keys_left() == []


def test_the_list_is_read_in_pieces_of_200(world):
	module.run_soon(WORK, [f"K{number}" for number in range(450)], QUEUE)

	world.run()

	assert len(world.done) == 450
	assert world.redis.longest_read == 200


def test_a_key_stays_on_the_list_until_its_work_is_done(world):
	module.run_soon(WORK, ["K1", "K2"], QUEUE)
	seen = []
	world.on_work = lambda key: seen.append((key, world.keys_left()))

	world.run()

	assert seen == [("K1", ["K1", "K2"]), ("K2", ["K2"])]


def test_a_job_that_died_leaves_its_keys_for_the_next_job(world):
	module.run_soon(WORK, ["K1", "K2"], QUEUE)

	def die(key):
		raise KeyboardInterrupt

	world.on_work = die
	with pytest.raises(KeyboardInterrupt):
		world.run()

	assert world.keys_left() == ["K1", "K2"]


def test_the_work_of_a_key_is_saved_before_the_next_key(world):
	module.run_soon(WORK, ["K1", "K2"], QUEUE)
	saved = []
	world.on_work = lambda key: saved.append((key, world.frappe.db.commit.call_count))

	world.run()

	assert saved == [("K1", 0), ("K2", 1)]


def test_a_failed_key_is_not_tried_again_in_the_same_run_but_a_minute_later(world):
	module.run_soon(WORK, ["K1", "K2"], QUEUE)
	world.failures = {"K1": 1}

	world.run()

	assert world.worked() == ["K1", "K2"]
	assert world.frappe.db.rollback.call_count == 1

	world.tick(0.9)

	assert len(world.asked) == 1

	world.tick(0.1)
	world.run()

	assert world.worked() == ["K1", "K2", "K1"]
	assert world.logged == []
	assert world.keys_left() == []


def test_a_key_that_keeps_failing_waits_1_5_and_30_minutes_and_then_goes_to_the_error_log_once(world):
	module.run_soon(WORK, ["K1"], QUEUE)
	world.failures = {"K1": 99}
	world.run()

	for minutes in (1, 5, 30):
		started = len(world.asked)
		world.tick(minutes - 0.1)
		assert len(world.asked) == started
		world.tick(0.1)
		world.run()

	assert world.worked() == ["K1", "K1", "K1", "K1"]
	assert len(world.logged) == 1
	assert "K1" in world.logged[0]["title"]
	assert world.logged[0]["message"] == "K1\n\nthe traceback"
	assert world.keys_left() == []

	world.tick(60)

	assert len(world.asked) == 4


def test_a_key_whose_work_says_try_later_waits_that_long_and_spends_no_try(world):
	module.run_soon(WORK, ["K1", "K2"], QUEUE)
	# More times than a key has tries.
	later = {"K1": 4}

	def try_later(key):
		if later.get(key):
			later[key] -= 1
			raise module.TryLater(10 * 60)

	world.on_work = try_later
	world.run()
	world.tick(9.9)

	assert world.worked() == ["K1", "K2"]

	for _ in range(4):
		world.tick(10)
		world.run()

	assert world.worked().count("K1") == 5
	assert world.logged == []
	assert world.keys_left() == []


def test_the_minute_event_queues_no_second_job_while_one_waits(world):
	module.run_soon(WORK, ["K1"], QUEUE)
	world.failures = {"K1": 1}
	world.run()
	module.run_soon(WORK, ["K2"], QUEUE)

	world.tick(1)

	assert len(world.asked) == 2

	world.run()

	assert world.worked() == ["K1", "K2", "K1"]


def test_a_key_asked_for_again_while_it_waits_is_worked_at_once_with_every_note_and_not_twice(world):
	module.run_soon(WORK, ["K1"], QUEUE, note="PR-1")
	world.failures = {"K1": 1}
	world.run()

	module.run_soon(WORK, ["K1"], QUEUE, note="PR-2")
	world.run()
	world.tick(60)

	assert world.done == [("K1", ["PR-1"]), ("K1", ["PR-1", "PR-2"])]
	assert len(world.asked) == 2


def test_nothing_is_added_when_the_save_rolls_back(world):
	world.frappe.db.after_commit.add.side_effect = None
	module.run_soon(WORK, ["K1"], QUEUE)

	world.frappe.db.after_rollback.add.call_args.args[0]()
	module.run_soon(WORK, ["K2"], QUEUE)
	world.frappe.db.after_commit.add.call_args.args[0]()

	assert world.keys_left() == ["K2"]
	assert len(world.asked) == 1


def test_the_asks_of_one_save_make_one_callback_one_push_and_one_job(world):
	world.frappe.db.after_commit.add.side_effect = None
	# A Stock Entry of 300 lines: one ask a line, for 3 parts.
	for line in range(300):
		module.run_soon(WORK, [f"K{line % 3}"], QUEUE, note="STE-1")

	world.frappe.db.after_commit.add.assert_called_once()
	world.frappe.db.after_commit.add.call_args.args[0]()

	assert world.redis.pushes[module._name(WORK, module.KEYS)] == 1
	assert world.keys_left() == ["K0", "K1", "K2"]
	assert len(world.asked) == 1

	world.run()

	assert world.done == [("K0", ["STE-1"]), ("K1", ["STE-1"]), ("K2", ["STE-1"])]


def test_the_keys_are_added_when_the_save_commits(world):
	world.frappe.db.after_commit.add.side_effect = None
	module.run_soon(WORK, ["K1"], QUEUE)

	world.frappe.db.after_commit.add.call_args.args[0]()

	assert world.keys_left() == ["K1"]
	assert len(world.asked) == 1


def test_two_jobs_that_run_at_once_do_not_work_the_same_key_twice(world):
	module.run_soon(WORK, ["K1"], QUEUE)
	world.state[world.asked[0]["job_id"]] = "started"
	module.run_soon(WORK, ["K2"], QUEUE)
	world.state[world.asked[1]["job_id"]] = "started"
	# The first job holds the turn; the second begins at the same time and leaves.
	world.on_work = lambda key: module.run_pieces(**world.asked[1]["kwargs"])
	module.run_pieces(**world.asked[0]["kwargs"])

	assert [key for key, _ in world.done] == ["K1", "K2"]


class AbandonedJobError(Exception):
	"""Stands in for RQ's error for a job whose worker died."""


class Killed(BaseException):
	"""The worker is killed while it works a key."""


def test_the_keys_of_a_job_whose_worker_was_killed_are_done_with_no_new_request(world):
	module.run_soon(WORK, ["K1", "K2"], QUEUE)

	def killed(key):
		world.on_work = None
		world.redis.dead = True
		raise Killed

	world.on_work = killed
	with pytest.raises(Killed):
		world.start(0)

	world.redis.dead = False
	world.fail(0, AbandonedJobError)
	world.run()

	assert [key for key, _ in world.done] == ["K1", "K1", "K2"]
	assert world.keys_left() == []
	world.frappe.init.assert_called_once_with(site="site1")


def test_a_job_that_failed_is_not_started_again_and_its_keys_wait_for_the_next_request(world):
	module.run_soon(WORK, ["K1"], QUEUE)
	world.frappe.get_attr.side_effect = [RuntimeError("the job was renamed"), world.work]
	with pytest.raises(RuntimeError):
		world.start(0)

	world.fail(0, RuntimeError)

	assert len(world.asked) == 1
	assert world.keys_left() == ["K1"]

	module.run_soon(WORK, ["K2"], QUEUE)
	world.run()

	assert [key for key, _ in world.done] == ["K1", "K2"]


def test_frappe_still_trims_its_failed_jobs_when_a_merged_job_fails(world):
	module.run_soon(WORK, ["K1"], QUEUE)

	world.fail(0, RuntimeError)

	world.truncate.assert_called_once()
