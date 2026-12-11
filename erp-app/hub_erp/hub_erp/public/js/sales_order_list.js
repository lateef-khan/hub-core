// License: MIT
// The ship queue's three bulk actions in the Sales Order list (hooks.py `doctype_list_js`), on the ticked orders:
// "Print pick sheets" for orders in Ready, and again for orders in Picking (their open sheet, nothing changed);
// "Reserve stock" for orders in Back ordered, and with "Allow part shipments" also for partly reserved orders in
// Ready; and "Hand over" for a Pickup point's orders in Ready for pickup (shipping/actions.py). In a fulfillment
// point's tab the list filters on the point of the order's lines; the actions then work on that point's lines only.
// The framework loads this after the ERP's own list script, so the ERP's onload and its actions run first and stay.
(() => {
	const settings = (frappe.listview_settings["Sales Order"] ||= {});
	// What the shipping buttons change: the orders and the notes (pick sheets) made for them.
	const SHIPPING_CHANGES = ["Sales Order", "Delivery Note"];
	const erpnext_onload = settings.onload;
	const COLORS = {
		"On hold": "red",
		"Awaiting payment": "yellow",
		"Back ordered": "orange",
		Ready: "blue",
		Picking: "purple",
		"Ready for pickup": "light-blue",
		"With partner": "cyan",
		Shipped: "green",
		Collected: "green",
	};

	settings.add_fields = [...(settings.add_fields || []), "ship_stage", "ship_priority"];
	settings.formatters = {
		...settings.formatters,
		ship_stage(value) {
			if (!value) return "";
			const color = COLORS[value] || "gray";
			return `<span class="indicator-pill ${color}">${frappe.utils.escape_html(__(value))}</span>`;
		},
	};

	settings.onload = (listview) => {
		if (erpnext_onload) erpnext_onload(listview);
		if (frappe.model.can_create("Delivery Note")) {
			listview.page.add_action_item(__("Print pick sheets"), () => print_pick_sheets(listview));
		}
		if (frappe.model.can_write("Sales Order")) {
			listview.page.add_action_item(__("Reserve stock"), () => reserve_stock(listview));
		}
		if (frappe.model.can_submit("Delivery Note")) {
			listview.page.add_action_item(__("Hand over"), () => hand_over(listview));
		}
	};

	const ticked = (listview) => listview.get_checked_items(true);

	// The point of the tab: the list's filter on the point of the order's lines, or null.
	function tab_point(listview) {
		const filter = (listview.filter_area?.get() || []).find(
			(rule) => rule[0] === "Sales Order Item" && rule[1] === "fulfillment_point" && rule[2] === "="
		);
		return filter ? filter[3] : null;
	}

	function print_pick_sheets(listview) {
		const orders = ticked(listview);
		if (!orders.length) return;
		// A company app may ask questions first (`hub_erp_ask_first`, docs/erp-app/company-hooks-ask-first.md); closing that box makes nothing.
		hub_erp.data
			.askFirst(
				"make_pick_sheets",
				"hub_erp.shipping.actions.make_pick_sheets",
				{ orders, point: tab_point(listview) },
				{
					clears: SHIPPING_CHANGES,
					freeze: true,
					freeze_message: __("Making pick sheets..."),
					title: "Print pick sheets",
				}
			)
			.then((message) => {
				if (!message) return;

				listview.refresh();
				// New and reprinted sheets print together, in queue order.
				const notes = message.pick_sheets.map((row) => row.delivery_note);
				const esc = frappe.utils.escape_html;
				const orders = (reprint) =>
					[
						...new Set(
							message.pick_sheets.filter((row) => row.reprint === reprint).map((row) => row.order)
						),
					]
						.map(esc)
						.join(", ");
				const lines = [__("{0} pick sheets made.", [message.delivery_notes.length])];
				if (message.delivery_notes.length) lines.push(__("New: {0}", [orders(false)]));
				if (message.reprinted.length) {
					lines.push(
						__("{0} pick sheets printed again, nothing changed: {1}", [
							message.reprinted.length,
							orders(true),
						])
					);
				}
				lines.push(...not_done(message, __("not in Ready or Picking")));
				if (!notes.length) {
					frappe.msgprint({ title: __("Print pick sheets"), message: lines.join("<br>") });
					return;
				}
				// The PDF opens from the dialog's button: a click, so the browser does not block the new tab.
				frappe.msgprint({
					title: __("Print pick sheets"),
					message: lines.join("<br>"),
					primary_action: {
						label: __("Open the PDF"),
						action: () => window.open(pdf_url(notes)),
					},
				});
			});
	}

	function reserve_stock(listview) {
		const orders = ticked(listview);
		if (!orders.length) return;
		hub_erp.data
			.act(
				"hub_erp.shipping.actions.reserve_stock",
				{ orders, point: tab_point(listview) },
				{ clears: SHIPPING_CHANGES, freeze: true, freeze_message: __("Reserving stock...") }
			)
			.then((message) => {
				listview.refresh();
				const ready = message.reserved.filter((row) => row.stage === "Ready").length;
				const lines = [
					__("Stock reserved for {0} orders; {1} of them are Ready.", [
						message.reserved.length,
						ready,
					]),
					...not_done(message, __("nothing to reserve in this stage")),
				];
				frappe.msgprint({ title: __("Reserve stock"), message: lines.join("<br>") });
			});
	}

	function hand_over(listview) {
		const orders = ticked(listview);
		if (!orders.length) return;
		hub_erp.data
			.act(
				"hub_erp.shipping.actions.hand_over",
				{ orders, point: tab_point(listview) },
				{ clears: SHIPPING_CHANGES, freeze: true, freeze_message: __("Handing over...") }
			)
			.then((message) => {
				listview.refresh();
				const lines = [
					__("{0} orders handed over.", [new Set(message.handed_over.map((row) => row.order)).size]),
					...not_done(message, __("not in Ready for pickup")),
				];
				frappe.msgprint({ title: __("Hand over"), message: lines.join("<br>") });
			});
	}

	// One line per order skipped or failed, with why.
	function not_done(message, wrong_stage) {
		const esc = frappe.utils.escape_html;
		return [
			...message.skipped.map(
				(row) =>
					`${esc(row.order)}: ${esc(row.reason ? __(row.reason) : wrong_stage)}` +
					(row.stage && !row.reason ? ` (${esc(__(row.stage))})` : "")
			),
			...message.failed.map((row) => `${esc(row.order)}: ${esc(row.error)}`),
		];
	}

	// No `format`: the framework prints each note in the Delivery Note's default print format, so a company's own default
	// (a Property Setter on Delivery Note) is what the packer gets.
	function pdf_url(notes) {
		const query = new URLSearchParams({
			doctype: "Delivery Note",
			name: JSON.stringify(notes),
			no_letterhead: "1",
		});
		return `/api/method/frappe.utils.print_format.download_multi_pdf?${query}`;
	}
})();
