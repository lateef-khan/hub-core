import { describe, expect, it, vi } from "vitest";
import { runDeskScript } from "./desk_script.js";

// The framework's view switcher, with the layout submenu it builds for the List row: a function that gives the rows. The rows
// have the shape of `get_layout_menu_items` and `get_cross_view_layout_items` of the framework version 16.
function load({
	doctype = "Sales Order",
	registered = ["Sales Order"],
	groups = [],
	rows,
	fails = false,
} = {}) {
	const click = vi.fn();
	const layout = (label, extra = {}) => ({
		label,
		onclick: () => click(label),
		...extra,
	});
	const items = rows || [
		layout("Default Layout", { selected: false }),
		{
			group: "Global Layouts",
			options: [
				layout("Drafts"),
				layout("Ship queue: Awaiting payment"),
				layout("Ship queue: Ready", { selected: true }),
				layout("To Deliver"),
				layout("Counter: Ready"),
			],
		},
		{ group: "Your Layouts", options: [layout("Ship queue: Ready")] },
		{
			group: "",
			options: [layout("Create Layout"), layout("Manage Layouts")],
		},
	];
	class ListViewSelect {
		constructor() {
			this.doctype = doctype;
		}
		get_layout_submenu() {
			return () => Promise.resolve(items);
		}
	}
	const server = vi.fn(() => (fails ? Promise.reject(new Error("offline")) : Promise.resolve(groups)));
	const loaded = runDeskScript("layout_menu_groups.js", {
		server,
		frappe: { views: { ListViewSelect }, boot: { layout_menu_group_doctypes: registered } },
	});
	const submenu = new ListViewSelect().get_layout_submenu({});
	return { ...loaded, submenu, items, click, server };
}

const GROUPS = [
	{
		label: "Ship queue",
		layouts: [
			{ name: "Ship queue: Awaiting payment", label: "Awaiting payment" },
			{ name: "Ship queue: Ready", label: "Ready" },
		],
	},
];

const labels = (rows) => rows.map((row) => row.label ?? row.group);

describe("a list's layout menu", () => {
	it("shows each point's tabs in one submenu named after the point, with the stage as each row's label", async () => {
		const { submenu, server } = load({ groups: GROUPS });
		const items = await submenu();
		expect(server).toHaveBeenCalledWith("hub_erp.layout_menu.groups.layout_menu_groups", {
			doctype: "Sales Order",
		});
		const global = items.find((item) => item.group === "Global Layouts");
		expect(labels(global.options)).toEqual(["Drafts", "Ship queue", "To Deliver", "Counter: Ready"]);
		expect(labels(global.options[1].submenu)).toEqual(["Awaiting payment", "Ready"]);
	});

	it("keeps the Default row, the personal layouts and the Create and Manage rows as they were", async () => {
		const { submenu } = load({ groups: GROUPS });
		const items = await submenu();
		expect(labels(items)).toEqual(["Default Layout", "Global Layouts", "Your Layouts", ""]);
		expect(labels(items[2].options)).toEqual(["Ship queue: Ready"]);
		expect(labels(items[3].options)).toEqual(["Create Layout", "Manage Layouts"]);
	});

	it("keeps what a tab row does and whether it is the one in use", async () => {
		const { submenu, click } = load({ groups: GROUPS });
		const items = await submenu();
		const ready = items[1].options[1].submenu[1];
		expect(ready.selected).toBe(true);
		ready.onclick();
		expect(click).toHaveBeenCalledWith("Ship queue: Ready");
	});

	it("puts the submenu where the point's first tab was", async () => {
		const { submenu } = load({
			groups: [
				{
					label: "Counter",
					layouts: [{ name: "Counter: Ready", label: "Ready" }],
				},
				...GROUPS,
			],
		});
		const global = (await submenu()).find((item) => item.group === "Global Layouts");
		expect(labels(global.options)).toEqual(["Drafts", "Ship queue", "To Deliver", "Counter"]);
	});

	it("leaves the list as the framework built it when no point has tabs", async () => {
		const { submenu, items } = load({ groups: [] });
		expect(await submenu()).toEqual(items);
	});

	it("leaves the list as the framework built it when the groups cannot be had", async () => {
		const { submenu, items } = load({ fails: true });
		expect(await submenu()).toEqual(items);
	});

	it("does not touch the layout menu of a DocType no app lists, and does not ask for the groups", async () => {
		const { submenu, items, server } = load({ doctype: "Task", groups: GROUPS });
		expect(await submenu()).toEqual(items);
		expect(server).not.toHaveBeenCalled();
	});

	it("groups the layouts of any DocType an app lists, asking for that DocType", async () => {
		const { submenu, server } = load({ doctype: "Task", registered: ["Task"], groups: GROUPS });
		const global = (await submenu()).find((item) => item.group === "Global Layouts");
		expect(labels(global.options[1].submenu)).toEqual(["Awaiting payment", "Ready"]);
		expect(server).toHaveBeenCalledWith("hub_erp.layout_menu.groups.layout_menu_groups", {
			doctype: "Task",
		});
	});
});
