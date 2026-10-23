// License: MIT
// The Attachments column: a few small pictures of the Item's files, then "+N". The server sends the first few files of
// a row (`row.attachments`: `{url, name, image, src}`) and how many there are in all (`row.attachment_count`).

// How many files are not drawn: the ones the server counted and did not send.
export function moreCount(row) {
	return Math.max(0, (row.attachment_count || 0) - (row.attachments || []).length);
}

// The label on the icon of a file that is not a picture: its extension, such as "PDF". "FILE" when it has none.
export function extensionOf(name) {
	const dot = String(name || "").lastIndexOf(".");
	const extension = dot >= 0 ? name.slice(dot + 1) : "";
	return extension ? extension.slice(0, 4).toUpperCase() : "FILE";
}
