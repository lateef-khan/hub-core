"""In an Ask AI run the agent works for a person, and a read or a list holds only what both may read
(docs/erp-app/ai-agent-rights/run-note.md). The framework is mocked: the agent's own rows and the person's own answer are
set here. `test_live_own_rights.py` checks the same on a site."""

from types import SimpleNamespace
from unittest import mock

from hub_erp.ai_agents import own_rights, run_note

AGENT_USER = "hub-ai-helper@erp.invalid"
PERSON = "alice@example.com"
NOTE = "Note"
PERSON_ROWS = "`tabNote`.`owner` = 'alice@example.com'"


class Row(dict):
	"""A permission row as the framework reads it: by key and by attribute."""

	__getattr__ = dict.get


class Site:
	"""The agent's own role reads every Note; the person reads only the Notes `person_reads` names."""

	def __init__(
		self,
		monkeypatch,
		*,
		person: str | None,
		person_rights: dict | None = None,
		shared: tuple[str, ...] = (),
	):
		self.person_reads = {"NOTE-1"}
		local = SimpleNamespace()
		frappe = mock.MagicMock(local=local, session=SimpleNamespace(user=AGENT_USER))
		frappe.db.escape = lambda value: f"'{value}'"
		monkeypatch.setattr(own_rights, "frappe", frappe)
		monkeypatch.setattr(run_note, "frappe", frappe)
		monkeypatch.setattr(own_rights, "get_roles", lambda user, with_standard=True: ["Hub AI helper"])
		monkeypatch.setattr(own_rights, "cint", int)
		frappe.get_meta = lambda doctype: SimpleNamespace(
			istable=False, permissions=[Row(role="Hub AI helper", permlevel=0, read=1)]
		)
		frappe.has_permission = lambda doctype, ptype="read", doc=None, user=None: (
			user == PERSON and doc.name in self.person_reads
		)
		monkeypatch.setattr(
			own_rights,
			"get_role_permissions",
			lambda doctype, user=None: {"read": 1} if person_rights is None else person_rights,
		)
		monkeypatch.setattr(
			own_rights, "share", SimpleNamespace(get_shared=lambda doctype, user=None: list(shared))
		)
		monkeypatch.setattr(own_rights, "build_match_conditions", lambda doctype, user=None: PERSON_ROWS)
		if person:
			setattr(local, run_note.REQUEST_KEY, (AGENT_USER, person))


def note(name: str) -> SimpleNamespace:
	return SimpleNamespace(doctype=NOTE, name=name, get=lambda field: None)


def test_with_a_person_the_agent_reads_a_record_both_may_read(monkeypatch):
	Site(monkeypatch, person=PERSON)

	assert own_rights.has_permission(note("NOTE-1"), "read", AGENT_USER) is True


def test_with_a_person_the_agent_does_not_read_a_record_the_person_may_not_read(monkeypatch):
	Site(monkeypatch, person=PERSON)

	assert own_rights.has_permission(note("NOTE-2"), "read", AGENT_USER) is False


def test_alone_the_agent_reads_what_its_own_role_reads(monkeypatch):
	Site(monkeypatch, person=None)

	assert own_rights.has_permission(note("NOTE-2"), "read", AGENT_USER) is True


def test_with_a_person_a_list_holds_only_the_person_rows(monkeypatch):
	Site(monkeypatch, person=PERSON)

	assert own_rights.permission_query_conditions(AGENT_USER, NOTE) == PERSON_ROWS


def test_with_a_person_who_may_not_read_the_doctype_a_list_holds_no_row(monkeypatch):
	Site(monkeypatch, person=PERSON, person_rights={})

	assert own_rights.permission_query_conditions(AGENT_USER, NOTE) == own_rights.NO_ROW


def test_alone_a_list_holds_what_its_own_role_reads(monkeypatch):
	Site(monkeypatch, person=None)

	assert own_rights.permission_query_conditions(AGENT_USER, NOTE) == ""


def test_with_a_person_who_has_only_shares_a_list_holds_only_the_shared_rows(monkeypatch):
	Site(monkeypatch, person=PERSON, person_rights={}, shared=("NOTE-1", "NOTE-3"))

	assert (
		own_rights.permission_query_conditions(AGENT_USER, NOTE) == "`tabNote`.`name` in ('NOTE-1', 'NOTE-3')"
	)


def test_with_a_person_who_may_only_select_the_doctype_a_list_holds_no_row(monkeypatch):
	Site(monkeypatch, person=PERSON, person_rights={"select": 1})

	assert own_rights.permission_query_conditions(AGENT_USER, NOTE) == own_rights.NO_ROW


def _child_table_of_note(monkeypatch, person):
	Site(monkeypatch, person=person)
	frappe = own_rights.frappe
	frappe.get_meta = lambda doctype: SimpleNamespace(
		istable=doctype == "Note Seen By", permissions=[Row(role="Hub AI helper", permlevel=0, read=1)]
	)
	frappe.get_all = lambda doctype, filters=None, pluck=None: [NOTE] if doctype == "DocField" else []


def test_with_a_person_a_child_table_list_holds_only_the_rows_under_the_person_parent_rows(monkeypatch):
	_child_table_of_note(monkeypatch, PERSON)

	assert own_rights.permission_query_conditions(AGENT_USER, "Note Seen By") == (
		"((`tabNote Seen By`.`parenttype` = 'Note' and `tabNote Seen By`.`parent` in "
		f"(select `name` from `tabNote` where {PERSON_ROWS})))"
	)


def test_alone_a_child_table_list_holds_the_rows_of_every_parent_its_own_role_reads(monkeypatch):
	_child_table_of_note(monkeypatch, None)

	assert (
		own_rights.permission_query_conditions(AGENT_USER, "Note Seen By")
		== "`tabNote Seen By`.`parenttype` in ('Note')"
	)


def test_with_a_person_the_agent_does_not_print_email_or_share_a_record_the_person_may_not_read(monkeypatch):
	Site(monkeypatch, person=PERSON)
	frappe = own_rights.frappe
	frappe.get_meta = lambda doctype: SimpleNamespace(
		istable=False,
		permissions=[Row(role="Hub AI helper", permlevel=0, read=1, print=1, email=1, share=1)],
	)

	shares = ("print", "email", "share")

	assert [own_rights.has_permission(note("NOTE-2"), ptype, AGENT_USER) for ptype in shares] == [False] * 3
	assert [own_rights.has_permission(note("NOTE-1"), ptype, AGENT_USER) for ptype in shares] == [True] * 3
