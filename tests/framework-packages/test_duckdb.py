"""The framework's own DuckDB code, on the duckdb version that Hub Core's override list puts in the ERP image.

The framework syncs a DocType's rows into a DuckDB file (DuckDB Sync, "Sync In Batches") and reads them back for its
snapshot reports. The test runs that code with no database: the field list and the rows are the test's own, and
everything that touches DuckDB is the framework's. It leaves out Long Int: the framework writes it as `bigint(20)`,
which DuckDB refuses at the framework's own duckdb version too.
"""

import datetime
from contextlib import contextmanager

import frappe
import pytest
from frappe.core.doctype.duckdb_sync.duckdb_sync import sync_using_pyarrow
from frappe.database import get_duckdb
from frappe.database.duckdb.database import get_type_map
from frappe.database.duckdb.schema import DuckDBTable
from frappe.database.mariadb.database import MariaDBDatabase

DOCTYPE = "Duck Probe"


class FieldList:
    """The one part of a DocType's metadata that the framework's DuckDB code reads."""

    def __init__(self, fields):
        self.fields = fields

    def get(self, key, default=None):
        return default

    def get_fieldnames_with_value(self, with_field_meta=False):
        return [frappe._dict(f) for f in self.fields]

    def get_valid_columns(self):
        return [*frappe.db.DEFAULT_COLUMNS, *(f["fieldname"] for f in self.fields)]


class Rows(MariaDBDatabase):
    """The framework's database class, answering every query with the test's rows instead of a server."""

    def __init__(self, rows):
        super().__init__(host="db.invalid", user="probe", password="probe")
        self.rows = rows

    def sql(self, query, *args, **kwargs):
        return iter([dict(r) for r in self.rows])

    @contextmanager
    def unbuffered_cursor(self):
        yield


@pytest.fixture
def site(tmp_path, monkeypatch):
    sites = tmp_path / "sites"
    (sites / "probe" / "private" / "files").mkdir(parents=True)
    (sites / "probe" / "logs").mkdir()
    (tmp_path / "logs").mkdir()
    (sites / "apps.txt").write_text("frappe\n")
    (sites / "common_site_config.json").write_text("{}")
    (sites / "probe" / "site_config.json").write_text("{}")
    monkeypatch.chdir(sites)
    frappe.init("probe", sites_path=str(sites))
    yield
    monkeypatch.undo()
    frappe.destroy()


A_DAY = datetime.datetime(2026, 12, 1, 9, 30, 15, 250000)

VALUES = {
    "Currency": 1234.5,
    "Int": 42,
    "Float": 0.25,
    "Percent": 12.5,
    "Check": 1,
    "Small Text": "small",
    "Long Text": "long",
    "Code": "print(1)",
    "Text Editor": "<p>editor</p>",
    "Markdown Editor": "# title",
    "HTML Editor": "<b>html</b>",
    "Date": datetime.date(2026, 12, 1),
    "Datetime": A_DAY,
    "Time": datetime.timedelta(hours=13, minutes=5, seconds=7),
    "Text": "text",
    "Data": "data",
    "Link": "Administrator",
    "Dynamic Link": "Guest",
    "Password": "secret",
    "Select": "Open",
    "Rating": 0.8,
    "Read Only": "read only",
    "Attach": "/files/a.pdf",
    "Attach Image": "/files/a.png",
    "Signature": "data:image/png;base64,AA==",
    "Color": "#123456",
    "Barcode": "0123456789012",
    "Geolocation": '{"type": "FeatureCollection", "features": []}',
    "Duration": 3600.0,
    "Icon": "star",
    "Phone": "+1 555 0100",
    "Autocomplete": "auto",
    "JSON": '{"a": 1}',
}

STANDARD = {
    "name": "PROBE-0001",
    "creation": A_DAY,
    "modified": A_DAY,
    "modified_by": "Administrator",
    "owner": "Administrator",
    "docstatus": 1,
    "idx": 3,
}


def test_the_sync_writes_a_row_of_every_field_type_and_reads_it_back(site, monkeypatch):
    fields = [{"fieldname": frappe.scrub(t), "fieldtype": t} for t in VALUES]
    row = STANDARD | {frappe.scrub(t): v for t, v in VALUES.items()}
    monkeypatch.setattr(frappe.local, "db", Rows([row]), raising=False)
    meta = FieldList(fields)
    monkeypatch.setattr(frappe, "get_meta", lambda doctype, cached=True: meta)

    assert set(VALUES) == set(get_type_map()) - {"Long Int"}

    table = DuckDBTable(DOCTYPE, meta=meta)
    conn = get_duckdb(False, "probe.duckdb")
    table.sync(conn)
    sync_using_pyarrow(conn, DOCTYPE, table)
    sync_using_pyarrow(conn, DOCTYPE, table)

    columns = ", ".join(f'"{c}"' for c in row)
    read = conn.execute(f'select {columns} from "tabDuck Probe"').fetchall()
    found = conn.execute(
        'select name from "tabDuck Probe" where "int" = ? and "date" = ?', [42, "2026-12-01"]
    ).fetchone()
    conn.close()

    expected = row | {"time": datetime.time(13, 5, 7)}
    assert read == [tuple(expected.values())]
    assert found == ("PROBE-0001",)
