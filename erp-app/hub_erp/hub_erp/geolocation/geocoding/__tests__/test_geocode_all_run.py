# License: MIT
"""A whole "Geocode all addresses" run: the real merged job (shared/merged_jobs.py), address geocoding, the service order
and the circuit breakers, with the Spirit run of 2026-11-12 as the story. There one Geoapify call failed in the middle of
548 Addresses, the second service could not answer, and every Address after it failed all its tries in 23 seconds.

The expected results come from the design notes: a key that fails is tried again later, not in the same run, with waits of
1, 5 and 30 minutes (merged_jobs.py); a service that does not answer is passed over for 10 minutes and its admins get one
alert that a rollback does not drop (outages.py); an Address no service could be asked for spends no try (address.py).

Frappe here keeps what it would keep: a value written is saved on commit and dropped on rollback, and so is a job queued
"after commit", as `frappe.db.rollback` resets `after_commit`. Both Redis servers are fakeredis; the clock is moved by the
test (time_machine)."""

from types import SimpleNamespace
from unittest import mock

import fakeredis
import pytest
import time_machine

from hub_erp.geolocation import outages, registry, settings
from hub_erp.geolocation.__tests__.frappe_cache import SITE, FrappeCache
from hub_erp.geolocation.geocoding import address
from hub_erp.geolocation.service import AddressService
from hub_erp.geolocation.types.failure_kind import FailureKind
from hub_erp.geolocation.types.place import Place
from hub_erp.geolocation.types.service_error import ServiceError
from hub_erp.shared import merged_jobs

START = 1_800_000_000


class Database:
	"""Frappe's database as the run uses it: the Addresses, and what a commit saves and a rollback drops."""

	def __init__(self, names):
		self.rows = {
			name: {"address_line1": name, "city": "Columbus", "geocode_status": ""} for name in names
		}
		self.pending = {}
		self.after_commit = Callbacks()
		self.after_rollback = Callbacks()

	def get_value(self, doctype, name, fields, as_dict=False):
		row = self.rows.get(name)
		return SimpleNamespace(**row, get=row.get) if row else None

	def set_value(self, doctype, name, values, update_modified=True):
		self.pending[name] = values

	def commit(self):
		for name, values in self.pending.items():
			self.rows[name].update(values)
		self.pending.clear()
		self.after_commit.run()
		self.after_rollback.clear()

	def rollback(self):
		self.pending.clear()
		self.after_commit.clear()
		self.after_rollback.run()

	def status(self, name):
		return self.rows[name].get("geocode_status")


class Callbacks:
	def __init__(self):
		self.waiting = []

	def add(self, callback):
		self.waiting.append(callback)

	def run(self):
		waiting, self.waiting = self.waiting, []
		for callback in waiting:
			callback()

	def clear(self):
		self.waiting = []


class Run:
	"""The site: Frappe, its job queue and its workers, two address services and the Addresses."""

	def __init__(self, names):
		self.db = Database(names)
		self.queue_redis = fakeredis.FakeRedis()
		self.cache = FrappeCache()
		self.jobs = []
		self.state = {}
		self.alerts = []
		self.error_log = []
		self.calls = []
		# Per service: what each of its calls does, in order; a call past the end answers.
		self.script = {"Geoapify": [], "LocationIQ": []}

	def enqueue(self, method, enqueue_after_commit=False, **kwargs):
		if enqueue_after_commit:
			self.db.after_commit.add(lambda: self.enqueue(method, **kwargs))
			return

		if method == outages.NOTIFY:
			self.alerts.append(kwargs["doc"]["subject"])
			return

		self.jobs.append(kwargs)
		self.state[kwargs["job_id"]] = "queued"

	def get_job(self, job_id):
		return mock.Mock(get_status=lambda: self.state[job_id]) if job_id in self.state else None

	def work_queued_jobs(self):
		while waiting := [job for job in self.jobs if self.state[job["job_id"]] == "queued"]:
			job = waiting[0]
			self.state[job["job_id"]] = "started"
			merged_jobs.run_pieces(job["merged_job"], job["queue_name"], job["runner_id"])
			self.state[job["job_id"]] = "finished"

	def geocode_all(self):
		"""The "Geocode all addresses" button: every Address, in one save."""
		address.queue_addresses(list(self.db.rows))
		self.db.commit()
		self.work_queued_jobs()

	def call(self, name):
		self.calls.append(name)
		script = self.script[name]
		failure = script.pop(0) if script else None
		if failure:
			raise ServiceError(f"{name} failed", failure)

		return Place("", "id", "", "", "", "", "", "", "", "", 39.7, -105.0)

	def found(self):
		return sorted(name for name in self.db.rows if self.db.status(name) == address.FOUND)

	def waiting(self):
		later = self.queue_redis.zrange(merged_jobs._name(address.JOB, merged_jobs.LATER), 0, -1)
		return sorted(key.decode() for key in later)


def service_row(name):
	row = mock.MagicMock()
	row.service = name
	row.get.side_effect = lambda field, default=None: {"service": name}.get(field, default)
	row.get_password.return_value = "key"
	return row


def names(first, last):
	return [f"ADDR-{number:02}" for number in range(first, last + 1)]


@pytest.fixture
def make_run():
	stack = []

	def make(addresses, rows=("Geoapify", "LocationIQ")):
		run = Run(addresses)

		def stand_in(name):
			return type(name, (AddressService,), {"geocode": lambda self, text: run.call(name)})

		services = {"Geoapify": stand_in("Geoapify"), "LocationIQ": stand_in("LocationIQ")}
		frappe = mock.MagicMock()
		frappe.local = SimpleNamespace(site=SITE, lang="en")
		frappe.db = run.db
		frappe.cache = run.cache
		frappe._dict = dict
		frappe.enqueue.side_effect = run.enqueue
		frappe.get_hooks.return_value = {name: [name] for name in services}
		frappe.get_attr.side_effect = lambda path: services.get(path) or address.geocode_address
		frappe.get_traceback.return_value = "the traceback"
		frappe.log_error.side_effect = lambda title, message: run.error_log.append(title)
		doc = mock.MagicMock()
		doc.get.side_effect = lambda field, default=None: {
			"geocode_addresses": 1,
			"address_services": [service_row(name) for name in rows],
		}.get(field, default)
		frappe.get_cached_doc.return_value = doc

		patches = [
			mock.patch.object(module, "frappe", frappe)
			for module in (address, settings, registry, outages, merged_jobs)
		]
		patches += [
			mock.patch.object(settings, "get_url", return_value="https://erp.example.com"),
			mock.patch.object(outages, "get_users_with_role", return_value=["admin@example.com"]),
			mock.patch.object(merged_jobs, "get_redis_conn", return_value=run.queue_redis),
			mock.patch.object(merged_jobs, "get_job", side_effect=run.get_job),
			# The quick retry's wait passes at once.
			mock.patch("time.sleep"),
		]
		for patch in patches:
			patch.start()
			stack.append(patch)

		travel = time_machine.travel(START, tick=False)
		run.clock = travel.start()
		stack.append(travel)
		return run

	yield make

	for patch in reversed(stack):
		patch.stop()


def tick(run, minutes):
	"""`minutes` go by; Frappe's scheduler runs the merged jobs' every-minute event, and the workers work the jobs."""
	run.clock.shift(minutes * 60)
	merged_jobs.move_due_keys()
	run.work_queued_jobs()


def test_one_failure_in_the_middle_of_the_run_leaves_only_that_address_for_later_and_the_alert_arrives(
	make_run,
):
	run = make_run(names(1, 6))
	# The third Address: Geoapify fails on its call and on the quick second call, and LocationIQ refuses its key.
	run.script["Geoapify"] = [None, None, FailureKind.SERVER_ERROR, FailureKind.SERVER_ERROR]
	run.script["LocationIQ"] = [FailureKind.REFUSED_KEY]

	run.geocode_all()

	assert run.found() == ["ADDR-01", "ADDR-02", "ADDR-04", "ADDR-05", "ADDR-06"]
	assert run.waiting() == ["ADDR-03"]
	assert run.error_log == []
	# Sent from the work of ADDR-03, which the merged job rolled back.
	assert run.alerts == [
		"LocationIQ refused its API key. No other address service is left, so address boxes are plain text boxes for now."
	]

	tick(run, 1)

	assert run.found() == names(1, 6)
	assert run.waiting() == []


def test_a_long_run_passes_a_down_service_over_for_10_minutes_and_uses_it_again_in_the_same_run(make_run):
	run = make_run(names(1, 20), rows=("Geoapify",))
	# Each Address takes the run a minute.
	run.script["Geoapify"] = [FailureKind.TIMEOUT] * 6
	read = run.db.get_value

	def slow_read(*args, **kwargs):
		run.clock.shift(60)
		return read(*args, **kwargs)

	run.db.get_value = slow_read

	run.geocode_all()

	# ADDR-01 to 03 fail at minutes 1 to 3 (Geoapify does not answer, twice each), and the third failure in a row opens
	# its breaker at minute 3. ADDR-04 to 12 (minutes 4 to 12) are not asked. At minute 13, 10 minutes on, Geoapify is
	# asked again, answers, and places the rest.
	assert run.found() == names(13, 20)
	assert run.waiting() == names(1, 12)
	assert run.calls.count("Geoapify") == 6 + 8
	assert run.alerts == [
		"Geoapify did not answer in time. No other address service is left, so address boxes are plain text boxes for now."
	]

	tick(run, 10)

	assert run.found() == names(1, 20)
	assert run.error_log == []
