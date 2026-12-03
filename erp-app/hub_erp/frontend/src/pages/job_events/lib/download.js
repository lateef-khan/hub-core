// License: MIT
// A day file's bytes, from the link `get_day_links` gave: a plain GET, never a HEAD, since the link is signed for GET only.
export async function download(url) {
	// data-call-ok: a signed link to the site's own bucket, not a call of the ERP.
	const response = await fetch(url, { credentials: "omit" });
	if (!response.ok) throw new Error(`HTTP ${response.status}`);

	return new Uint8Array(await response.arrayBuffer());
}
