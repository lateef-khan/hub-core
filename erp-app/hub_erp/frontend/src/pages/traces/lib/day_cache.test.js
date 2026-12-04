import { describe, expect, it } from "vitest";

import { openDayCache, opfsStore } from "./day_cache.js";

// A fake of the browser's private file system (OPFS): folders and files, as `navigator.storage.getDirectory()` gives.
function fakeFolder() {
	const folders = new Map();
	const files = new Map();
	return {
		files,
		async getDirectoryHandle(name, { create } = {}) {
			if (!folders.has(name)) {
				if (!create) throw new DOMException("missing", "NotFoundError");
				folders.set(name, fakeFolder());
			}
			return folders.get(name);
		},
		async getFileHandle(name, { create } = {}) {
			if (!files.has(name) && !create) throw new DOMException("missing", "NotFoundError");
			return {
				kind: "file",
				name,
				getFile: async () => fakeFile(files.get(name) ?? new Uint8Array()),
				createWritable: async () => {
					let written = new Uint8Array();
					return {
						write: async (bytes) => (written = new Uint8Array([...written, ...bytes])),
						close: async () => files.set(name, written),
					};
				},
			};
		},
		async removeEntry(name) {
			files.delete(name);
		},
		async *values() {
			for (const name of files.keys()) yield { kind: "file", name, getFile: async () => fakeFile(files.get(name)) };
		},
	};
}

// A file as `getFile()` gives it (jsdom's Blob has no `arrayBuffer`).
function fakeFile(content) {
	return { size: content.byteLength, arrayBuffer: async () => content.slice().buffer };
}

const bytes = (size, fill = 1) => new Uint8Array(size).fill(fill);

// A clock the test moves: the cache's "last used" times.
function clock(start = 1000) {
	let time = start;
	return { now: () => time, tick: () => (time += 1) };
}

async function cacheOf(root, site, cap, time = clock()) {
	return { cache: await openDayCache(await opfsStore(root, site), { cap, now: time.now }), time };
}

describe("the browser cache of day files", () => {
	it("gives a day's file back only for the version tag it was kept under", async () => {
		const { cache } = await cacheOf(fakeFolder(), "erp.example.com", 1000);

		await cache.put("2026-12-01", '"9b2cf5"', bytes(10, 7));

		expect(await cache.get("2026-12-01", '"9b2cf5"')).toEqual(bytes(10, 7));
		expect(await cache.get("2026-12-01", '"a00001"')).toBeNull();
		expect(await cache.get("2026-12-02", '"9b2cf5"')).toBeNull();
	});

	it("keeps one file a day: a new version tag replaces the old file", async () => {
		const { cache } = await cacheOf(fakeFolder(), "erp.example.com", 1000);

		await cache.put("2026-12-01", '"old"', bytes(10));
		await cache.put("2026-12-01", '"new"', bytes(20));

		expect(await cache.get("2026-12-01", '"old"')).toBeNull();
		expect(await cache.usage()).toBe(20);
	});

	it("drops the files used longest ago once the site's files pass the cap", async () => {
		const { cache, time } = await cacheOf(fakeFolder(), "erp.example.com", 250);

		await cache.put("2026-11-01", "a", bytes(100));
		time.tick();
		await cache.put("2026-11-02", "b", bytes(100));
		time.tick();
		await cache.get("2026-11-01", "a");
		time.tick();
		await cache.put("2026-11-03", "c", bytes(100));

		expect(await cache.get("2026-11-02", "b")).toBeNull();
		expect(await cache.get("2026-11-01", "a")).not.toBeNull();
		expect(await cache.get("2026-11-03", "c")).not.toBeNull();
		expect(await cache.usage()).toBe(200);
	});

	it("keeps no file larger than the cap", async () => {
		const { cache } = await cacheOf(fakeFolder(), "erp.example.com", 50);

		await cache.put("2026-11-01", "a", bytes(60));

		expect(await cache.get("2026-11-01", "a")).toBeNull();
		expect(await cache.usage()).toBe(0);
	});

	it("keeps each site's files apart, and a cap is for one site", async () => {
		const root = fakeFolder();
		const time = clock();
		const first = (await cacheOf(root, "one.example.com", 150, time)).cache;
		const second = (await cacheOf(root, "two.example.com", 150, time)).cache;

		await first.put("2026-12-01", "a", bytes(100));
		await second.put("2026-12-01", "a", bytes(100, 2));

		expect(await first.get("2026-12-01", "a")).toEqual(bytes(100));
		expect(await second.get("2026-12-01", "a")).toEqual(bytes(100, 2));
	});

	it("still knows the files after the page is opened again", async () => {
		const root = fakeFolder();
		const time = clock();
		await (await cacheOf(root, "erp.example.com", 1000, time)).cache.put("2026-12-01", "a", bytes(10));

		const again = (await cacheOf(root, "erp.example.com", 1000, time)).cache;

		expect(await again.get("2026-12-01", "a")).toEqual(bytes(10));
		expect(await again.usage()).toBe(10);
	});
});
