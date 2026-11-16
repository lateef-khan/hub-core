import { describe, expect, it } from "vitest";
import { addChildren, indexRows, flatten, moveFocus, searchIndex, searchResult } from "../tree.js";

// A small Issue Type tree, in the order the server sends it (by `lft`).
const row = (name, parent = null, has_children = false, pickable = true) => ({ name, parent, has_children, pickable });
const ISSUE_TYPES = [
	row("Treadmill", null, true),
	row("Belt", "Treadmill", true),
	row("Slipping", "Belt"),
	row("Off-center", "Belt"),
	row("Motor", "Treadmill", true),
	row("Overheating", "Motor"),
	row("Elliptical", null, true),
	row("Squeak", "Elliptical"),
];

const names = (entries) => entries.map((entry) => entry.name ?? entry.kind);

describe("flatten", () => {
	it("lists only the top level when nothing is open", () => {
		const index = indexRows(ISSUE_TYPES, true);

		expect(names(flatten(index, new Set()))).toEqual(["Treadmill", "Elliptical"]);
	});

	it("puts an open group's rows right under it, one level deeper", () => {
		const index = indexRows(ISSUE_TYPES, true);

		const entries = flatten(index, new Set(["Treadmill", "Belt"]));

		expect(entries.map((entry) => [entry.name, entry.level])).toEqual([
			["Treadmill", 0],
			["Belt", 1],
			["Slipping", 2],
			["Off-center", 2],
			["Motor", 1],
			["Elliptical", 0],
		]);
	});

	it("tells each row which guide lines to the left go on past it", () => {
		const index = indexRows(ISSUE_TYPES, true);

		const entries = flatten(index, new Set(["Treadmill", "Belt"]));
		const slipping = entries.find((entry) => entry.name === "Slipping");
		const offCenter = entries.find((entry) => entry.name === "Off-center");
		const motor = entries.find((entry) => entry.name === "Motor");

		// Under Slipping: Treadmill has a sibling below (Elliptical), Belt has one (Motor).
		expect(slipping).toMatchObject({ lines: [true, true], last: false });
		// Off-center is Belt's last row.
		expect(offCenter).toMatchObject({ lines: [true, true], last: true });
		// Motor is Treadmill's last row.
		expect(motor).toMatchObject({ lines: [true], last: true });
	});

	it("shows one Loading row under an open group whose rows are on the way", () => {
		const index = indexRows([row("Stores", null, true), row("Transit")], false);

		const entries = flatten(index, new Set(["Stores"]), new Set(["Stores"]));

		expect(names(entries)).toEqual(["Stores", "loading", "Transit"]);
		expect(entries[1].level).toBe(1);
	});

	it("ends a group that has more rows on the server with one Show more row", () => {
		const index = indexRows([row("Stores", null, true)], false);
		addChildren(index, "Stores", [row("Bin 1", "Stores"), row("Bin 2", "Stores")], 40);

		expect(names(flatten(index, new Set(["Stores"])))).toEqual(["Stores", "Bin 1", "Bin 2", "more"]);
	});

	it("drops a group's Show more row once the server says its last page came", () => {
		const index = indexRows([row("Stores", null, true)], false);
		addChildren(index, "Stores", [row("Bin 1", "Stores")], 40);
		addChildren(index, "Stores", [], null);

		expect(names(flatten(index, new Set(["Stores"])))).toEqual(["Stores", "Bin 1"]);
	});

	it("gives no arrow to a group of a whole tree when none of its rows came (the filters left them out)", () => {
		const index = indexRows([row("Stores", null, true), row("Transit")], true);

		expect(flatten(index, new Set(["Stores"]))).toMatchObject([{ name: "Stores", open: false }, { name: "Transit" }]);
		expect(index.nodes.get("Stores").has_children).toBe(false);
	});

	it("ends the top level of a big tree with Show more when the server has more top rows", () => {
		const index = indexRows([], false);
		addChildren(index, null, [row("Stores"), row("Transit")], 40);

		expect(names(flatten(index, new Set()))).toEqual(["Stores", "Transit", "more"]);
	});

	it("puts a row whose parent the user may not see at the top level", () => {
		const index = indexRows([row("Bin 1", "Hidden Store"), row("Transit")], true);

		expect(names(flatten(index, new Set()))).toEqual(["Bin 1", "Transit"]);
	});
});

describe("searchIndex", () => {
	it("keeps the rows that match and the groups above them, and opens those groups", () => {
		const index = indexRows(ISSUE_TYPES, true);

		const found = searchIndex(index, "slip");

		expect(names(flatten(found.index, found.open))).toEqual(["Treadmill", "Belt", "Slipping"]);
		expect(found.matches).toEqual(["Slipping"]);
	});

	it("matches without regard to case, anywhere in the name", () => {
		const index = indexRows(ISSUE_TYPES, true);

		expect(searchIndex(index, "HEAT").matches).toEqual(["Overheating"]);
	});

	it("keeps a matched group closed, with all its rows, so a person can open it", () => {
		const index = indexRows(ISSUE_TYPES, true);

		const found = searchIndex(index, "belt");

		expect(names(flatten(found.index, found.open))).toEqual(["Treadmill", "Belt"]);
		expect(names(flatten(found.index, new Set([...found.open, "Belt"])))).toEqual([
			"Treadmill",
			"Belt",
			"Slipping",
			"Off-center",
		]);
	});

	it("matches a row's title too (an Employee's name, where the name is a code)", () => {
		const employees = [
			{ ...row("HR-EMP-00001", null, true), title: "Dana Brooks" },
			{ ...row("HR-EMP-00002", "HR-EMP-00001"), title: "Ana Ortiz" },
		];

		const found = searchIndex(indexRows(employees, true), "ortiz");

		expect(names(flatten(found.index, found.open))).toEqual(["HR-EMP-00001", "HR-EMP-00002"]);
		expect(found.matches).toEqual(["HR-EMP-00002"]);
	});

	it("finds nothing for a text no name has", () => {
		const index = indexRows(ISSUE_TYPES, true);

		const found = searchIndex(index, "squeaky door");

		expect(flatten(found.index, found.open)).toEqual([]);
		expect(found.matches).toEqual([]);
	});
});

describe("searchResult", () => {
	it("opens the groups the server sent above its matches, and marks the rows the server marked", () => {
		// What the server sends for "loading dock": Bin 1 (its title is "Loading Dock") and the groups above it.
		const rows = [
			{ ...row("Stores", null, true), match: false },
			{ ...row("Aisle A", "Stores", true), match: false },
			{ ...row("Bin 1", "Aisle A"), title: "Loading Dock", match: true },
		];

		const found = searchResult(rows);

		expect(names(flatten(found.index, found.open))).toEqual(["Stores", "Aisle A", "Bin 1"]);
		expect(found.matches).toEqual(["Bin 1"]);
	});
});

describe("moveFocus", () => {
	const keys = ["Treadmill", "Belt", "Slipping", "create", "search"];

	it("goes to the first row when nothing has focus yet", () => {
		expect(moveFocus(keys, null, 1)).toBe("Treadmill");
	});

	it("goes down and up one row", () => {
		expect(moveFocus(keys, "Belt", 1)).toBe("Slipping");
		expect(moveFocus(keys, "Belt", -1)).toBe("Treadmill");
	});

	it("stops at the ends of the list", () => {
		expect(moveFocus(keys, "search", 1)).toBe("search");
		expect(moveFocus(keys, "Treadmill", -1)).toBe("Treadmill");
	});
});
