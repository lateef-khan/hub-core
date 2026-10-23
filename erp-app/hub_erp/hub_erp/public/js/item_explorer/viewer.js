// License: MIT
// The file viewer of the Item Explorer's Attachments column: what a click on a small picture or on "+N" opens. These are
// the rules of the viewer; FileViewer.vue draws it. The row carries only its first few files, so the viewer opens on
// those at once and swaps in the Item's whole list when `hub_erp.item_explorer.api.get_files` answers.

// The state of a viewer opened from `row`: the files the row has, and the one to show first. `url` is the file that
// was clicked; with none ("+N") it is the first file the row did not send, when the list arrives.
export function openState(row, url = "") {
	const files = row.attachments || [];
	const found = files.findIndex((file) => file.url === url);
	return {
		itemCode: row.item_code,
		files,
		index: Math.max(0, found),
		// The "+N" click wants a file the row did not send, so it waits for the list.
		wantsMore: !url,
		skip: files.length,
		loading: true,
	};
}

// `state` with the Item's whole list in place of the row's few. It stays on the file the user is looking at; after a
// "+N" click that is the first file the row did not send.
export function withFiles(state, files) {
	if (!files.length) return { ...state, loading: false };
	const shown = state.files[state.index];
	const kept = shown ? files.findIndex((file) => file.url === shown.url) : -1;
	const index = state.wantsMore ? Math.min(state.skip, files.length - 1) : Math.max(0, kept);
	return { ...state, files, index, wantsMore: false, loading: false };
}

// The index `step` files on (1 next, -1 previous), going round at either end.
export function stepIndex(index, count, step) {
	return count ? (((index + step) % count) + count) % count : 0;
}

// What a key press does in the viewer: "next", "prev" or "close"; null for any other key.
export function actionOf(key) {
	if (key === "ArrowRight") return "next";
	if (key === "ArrowLeft") return "prev";
	if (key === "Escape") return "close";
	return null;
}
