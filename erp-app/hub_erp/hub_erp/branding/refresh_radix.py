# License: MIT
"""Rebuilds `data/radix_colors.json`, the Radix Colors scales the theme is made of (`radix.py`).

The source is the npm package `@radix-ui/colors` (https://github.com/radix-ui/colors), MIT, Copyright (c) 2021 Radix.
Its notice is `data/RADIX-COLORS-LICENSE`. Each scale is two files of the package, `<name>.css` (light) and
`<name>-dark.css` (dark), each with 12 steps `--<name>-1` to `--<name>-12` as sRGB hex. To refresh the scales:

    npm pack @radix-ui/colors@<VERSION> && tar -xzf radix-ui-colors-<VERSION>.tgz
    python3 -I hub_erp/branding/refresh_radix.py package <VERSION>

then commit the new `data/radix_colors.json`, and the package's LICENSE as `data/RADIX-COLORS-LICENSE` if it changed.
"""

import json
import re
import sys
from pathlib import Path

DATA = Path(__file__).parent / "data" / "radix_colors.json"
SOURCE = "https://github.com/radix-ui/colors"

ACCENTS = (
	"tomato", "red", "ruby", "crimson", "pink", "plum", "purple", "violet", "iris", "indigo", "blue", "cyan", "teal",
	"jade", "green", "grass", "brown", "orange", "sky", "mint", "lime", "yellow", "amber", "gold", "bronze",
)  # fmt: skip
GRAYS = ("gray", "mauve", "slate", "sage", "olive", "sand")


def read_scale(css: str, name: str) -> list[str]:
	"""The 12 sRGB steps of the file's first block. A later block is the Display P3 copy, for wide-gamut screens."""
	block = css.split("}", 1)[0]
	steps = dict(re.findall(rf"--{name}-(\d+):\s*(#[0-9a-fA-F]{{6}});", block))
	if sorted(steps, key=int) != [str(step) for step in range(1, 13)]:
		raise SystemExit(f"{name}: the first block does not have the 12 steps as #RRGGBB.")

	return [steps[str(step)].lower() for step in range(1, 13)]


def convert(package: Path, version: str) -> dict:
	scales = {
		name: {
			"light": read_scale((package / f"{name}.css").read_text(), name),
			"dark": read_scale((package / f"{name}-dark.css").read_text(), name),
		}
		for name in ACCENTS + GRAYS
	}

	return {
		"source": SOURCE,
		"package": "@radix-ui/colors",
		"version": version,
		"license": "MIT, Copyright (c) 2021 Radix (RADIX-COLORS-LICENSE)",
		"accents": list(ACCENTS),
		"grays": list(GRAYS),
		"scales": scales,
	}


def write(data: dict) -> None:
	"""One scale and mode a line, so a refresh shows as a short diff."""
	head = {key: value for key, value in data.items() if key != "scales"}
	lines = [
		f'  "{name}": {{"light": {json.dumps(modes["light"])}, "dark": {json.dumps(modes["dark"])}}}'
		for name, modes in data["scales"].items()
	]

	DATA.write_text(json.dumps(head)[:-1] + ', "scales": {\n' + ",\n".join(lines) + "\n}}\n")


if __name__ == "__main__":
	write(convert(Path(sys.argv[1]), sys.argv[2]))
