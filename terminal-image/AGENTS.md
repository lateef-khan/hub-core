# Rules for this terminal

This is a locked-down Linux container. Use it to make Excel files and chart reports with Python.
It has no company data and no secrets. Bring the data in yourself, from the chat or from your tools.

## Python

- Python 3.12 is first on the path. It has these packages at fixed versions: pandas, numpy,
  openpyxl, XlsxWriter, matplotlib. `uv pip list` shows the exact versions.
- Check what is installed before you add anything. Use the base packages when they do the job.
- If a package is missing, or you need a newer version than the base one, use uv for that one
  script: `uv run --with "package==1.2.3" script.py`. Name the exact version. Repeat `--with` for
  more packages. The packages are installed into a temporary environment that is deleted every
  night. The base environment never changes.
- A script that needs only its own packages can list them in a PEP 723 block at the top, then run
  with `uv run script.py`. The block must list every package the script imports, base ones too.
- Do not run `pip install`. It does not work here.
- The only internet access is the Python package index. Do not try to reach other sites.

## Files

- Put working files in `~/scratch`. It is deleted every night.
- Put every finished report in `~/outputs`. Name it with the date and what it shows, such as
  `2026-10-25-parts-sales-by-month.xlsx`. Never overwrite an older report: make a new file.
- Files in `~/outputs` are kept for {{OUTPUT_DAYS}} days, then deleted. Tell the user the file name
  and that it is kept for {{OUTPUT_DAYS}} days.
- The terminal is shared by everyone who uses it. Do not put a person's private data in a file name.

## Reports

- For Excel files and charts, load the skill `excel-and-charts` from your list of skills first.
- A chart in matplotlib needs no screen: the backend is already `Agg`. Save it as PNG.
- Check the file before you tell the user it is done: open it again and count rows and sheets.
