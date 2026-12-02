# License: MIT
"""Rebuilds `data/iso_3166_2.json`, the list of states and provinces that Hub Core loads into the ERP's Code List.

The source is the Debian `iso-codes` package (https://salsa.debian.org/iso-codes-team/iso-codes), file `data/iso_3166-2.json`,
which follows the ISO 3166-2 standard and is released under LGPL-2.1-or-later. To refresh the list:

    curl -fsSL https://salsa.debian.org/iso-codes-team/iso-codes/-/raw/v<VERSION>/data/iso_3166-2.json -o iso_3166-2.json
    python3 -I hub_erp/state_list/refresh_data.py iso_3166-2.json <VERSION>

then commit the new `data/iso_3166_2.json`. A site picks up the rows it lacks on its next migrate (`load.py`); it never
changes or deletes a row it has, so a code ISO renames or drops stays on the sites that already have it.
"""

import json
import sys
from pathlib import Path

DATA = Path(__file__).parent / "data" / "iso_3166_2.json"
SOURCE = "https://salsa.debian.org/iso-codes-team/iso-codes"


def convert(source: dict, version: str) -> dict:
	"""The file Hub Core ships: each subdivision as `[code, name]` (`["US-TX", "Texas"]`), in code order."""
	rows = sorted((row["code"], row["name"]) for row in source["3166-2"])

	return {
		"source": SOURCE,
		"version": version,
		"license": "LGPL-2.1-or-later",
		"subdivisions": [list(row) for row in rows],
	}


def render(converted: dict) -> str:
	"""The JSON text, one subdivision on each line, so a refresh shows in a diff as the rows that changed."""
	head = {key: value for key, value in converted.items() if key != "subdivisions"}
	rows = ",\n".join(json.dumps(row, ensure_ascii=False) for row in converted["subdivisions"])

	return json.dumps(head, ensure_ascii=False)[:-1] + f', "subdivisions": [\n{rows}\n]}}\n'


if __name__ == "__main__":
	source_file, version = sys.argv[1:3]
	converted = convert(json.loads(Path(source_file).read_text(encoding="utf-8")), version)
	DATA.write_text(render(converted), encoding="utf-8")
