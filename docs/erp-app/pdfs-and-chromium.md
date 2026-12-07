# PDFs and Chromium

The framework 16 makes a PDF from a print format whose PDF generator is Chrome with Chromium. The framework's
documentation ([PDF generation](https://docs.frappe.io/framework/user/en/printing/pdf-generation))
says where it gets the browser: it is "downloaded into the bench's `chromium` folder the first time it
is needed, or ahead of time with `bench setup-chrome`", and for a server that cannot download, "set
`chromium_path` in `common_site_config.json` to an installed Chromium". In code, `find_or_download_chromium_executable`
(`frappe/utils/print_utils.py`) uses `chromium_path` from the common site config when it names a program
(`shutil.which`), and only then looks in the `chromium` folder and downloads.

The downloaded build needs system libraries (libatk-bridge) that frappe_docker's image does not have. It never
starts, and the PDF comes out with 0 pages. frappe_docker's production Containerfile installs the
right browser, `chromium-headless-shell` (`ARG INSTALL_CHROMIUM=true`), but it does not set `chromium_path`.

So Hub Core sets it. The `configurator` service of the ops kit's `compose.yaml` runs on every `up` and every
`prod-update`, and writes `chromium_path` = `/usr/bin/chromium-headless-shell` into `sites/common_site_config.json`,
for every site on the bench. It writes it only when that program exists in the image and the key is empty: a
`chromium_path` a company set itself stays. The company image's Dockerfile runs `chromium-headless-shell --version`,
so a build that left the browser out, or one that cannot start, stops at once and not at the first PDF. The test
site's image (`erp-app/test-site`) does the same.

A company that builds its own image outside the ops kit needs the same two things: `chromium-headless-shell`
installed (leave `INSTALL_CHROMIUM` on), and `bench set-config -g chromium_path /usr/bin/chromium-headless-shell`.

Hub Core sets Print Settings > PDF Generator to "chrome" once; see [Site defaults](site-defaults.md).
