// License: MIT
// The browser's own copy of the day files it downloaded (docs/erp-app/traces-page-loading.md, "The browser's cache"): kept in the
// browser's private file system (OPFS), one folder for each site, one file for each day, named by the day and the file's
// version tag (`etag`). A day is downloaded again only when its tag changed. A site's files hold at most `cap` bytes: past
// that, the files used longest ago go first.

// The most a site's day files take in the browser.
export const CACHE_CAP = 200 * 1024 * 1024;

// The top folder of the traces files in the browser's private file system.
const FOLDER = "hub-traces";
// When each file was last used, so the oldest goes first. It survives a reload.
const INDEX = "index.json";
const SUFFIX = ".parquet";

// The folder of one site's files in `root` (the browser's `navigator.storage.getDirectory()`).
export async function opfsStore(root, site) {
	const top = await root.getDirectoryHandle(FOLDER, { create: true });
	const folder = await top.getDirectoryHandle(encodeURIComponent(site), { create: true });
	return {
		async list() {
			const files = [];
			for await (const entry of folder.values()) {
				if (entry.kind === "file") files.push({ name: entry.name, size: (await entry.getFile()).size });
			}
			return files;
		},
		async read(name) {
			try {
				const handle = await folder.getFileHandle(name);
				return new Uint8Array(await (await handle.getFile()).arrayBuffer());
			} catch (error) {
				if (error?.name === "NotFoundError") return null;
				throw error;
			}
		},
		async write(name, bytes) {
			const writable = await (await folder.getFileHandle(name, { create: true })).createWritable();
			await writable.write(bytes);
			await writable.close();
		},
		remove: (name) => folder.removeEntry(name),
	};
}

// `store` is one site's folder (`opfsStore`). `now` gives the time a file is used.
export async function openDayCache(store, { cap = CACHE_CAP, now = Date.now } = {}) {
	const used = await readIndex(store);
	const sizes = new Map();
	for (const { name, size } of await store.list()) {
		if (name.endsWith(SUFFIX)) sizes.set(name, size);
	}

	const total = () => [...sizes.values()].reduce((sum, size) => sum + size, 0);
	const saveIndex = () => store.write(INDEX, new TextEncoder().encode(JSON.stringify(Object.fromEntries(used))));

	async function remove(name) {
		await store.remove(name);
		sizes.delete(name);
		used.delete(name);
	}

	return {
		// The day's file kept under `etag`, or null.
		async get(day, etag) {
			const name = fileName(day, etag);
			if (!sizes.has(name)) return null;

			const kept = await store.read(name);
			if (!kept) {
				sizes.delete(name);
				return null;
			}

			used.set(name, now());
			await saveIndex();
			return kept;
		},

		// Keeps the day's file under `etag`, in place of the day's file of any other tag.
		async put(day, etag, bytes) {
			const name = fileName(day, etag);
			for (const other of sizes.keys()) {
				if (other !== name && other.startsWith(`${day}.`)) await remove(other);
			}

			if (bytes.byteLength > cap) return;

			await store.write(name, bytes);
			sizes.set(name, bytes.byteLength);
			used.set(name, now());

			const oldestFirst = [...sizes.keys()].filter((kept) => kept !== name).sort((a, b) => (used.get(a) ?? 0) - (used.get(b) ?? 0));
			while (total() > cap && oldestFirst.length) await remove(oldestFirst.shift());

			await saveIndex();
		},

		// The bytes the site's files take.
		usage: async () => total(),
	};
}

// The file of a day under a version tag. A tag can hold quotes, so it is written as hex.
function fileName(day, etag) {
	const hex = [...new TextEncoder().encode(String(etag))].map((byte) => byte.toString(16).padStart(2, "0")).join("");
	return `${day}.${hex}${SUFFIX}`;
}

async function readIndex(store) {
	const kept = await store.read(INDEX);
	if (!kept) return new Map();

	try {
		const index = JSON.parse(new TextDecoder().decode(kept));
		return new Map(Object.entries(index).filter(([, time]) => typeof time === "number"));
	} catch {
		return new Map();
	}
}
