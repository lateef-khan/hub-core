// License: MIT
// The "Picked" tray: one line for each picked part, with its quantity to type, its UOM, where it came from, and a
// button to take it out. The quantity is typed here and not in the grid: a cell edit is lost when the grid redraws.

const STYLE_ID = "hub-parts-tray-style";
const STYLE = `
.parts-tray { position: fixed; top: calc(var(--navbar-height, 48px) + 8px); right: 8px; bottom: 8px; width: 340px;
	z-index: 10; display: flex; flex-direction: column; background: var(--card-bg, #fff);
	border: 1px solid var(--border-color, #d1d8dd); border-radius: var(--border-radius-md, 8px);
	box-shadow: var(--shadow-lg, 0 4px 12px rgba(0,0,0,.15)); }
.parts-tray[hidden] { display: none; }
.parts-tray__head { display: flex; align-items: center; gap: 8px; padding: 10px 12px; border-bottom: 1px solid var(--border-color, #d1d8dd); }
.parts-tray__title { flex: 1; font-weight: 600; }
.parts-tray__list { flex: 1; overflow-y: auto; }
.parts-tray__empty { padding: 16px 12px; color: var(--text-muted, #6c7680); }
.parts-tray__row { display: grid; grid-template-columns: minmax(0, 1fr) auto 32px auto; gap: 2px 8px; align-items: center; padding: 8px 12px; border-bottom: 1px solid var(--border-color, #ebeef0); }
.parts-tray__name, .parts-tray__source { grid-column: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.parts-tray__source { grid-row: 2; font-size: var(--text-xs, 11px); color: var(--text-muted, #6c7680); }
.parts-tray-open .page-body { padding-right: 356px; }
.parts-tray__qty { width: 76px; text-align: right; }
.parts-tray__qty.invalid { border-color: var(--red-500, #e24c4c); }
.parts-tray__uom { min-width: 28px; color: var(--text-muted, #6c7680); }
.parts-tray__remove { grid-row: 1 / 3; grid-column: 4; border: 0; background: none; color: var(--text-muted, #6c7680); cursor: pointer; }
.parts-tray__remove:hover { color: var(--red-500, #e24c4c); }
.parts-tray-toggle { position: fixed; top: calc(var(--navbar-height, 48px) + 8px); right: 8px; z-index: 10; }
.parts-tray-toggle[hidden] { display: none; }
`;

const escape_html = (text) => frappe.utils.escape_html(text == null ? "" : String(text));

function source_text(source) {
	if (!source) return "";
	if (source.alternative_of) return __("alternative for {0}", [source.alternative_of]);
	return source.bom ? __("from {0}", [source.bom]) : "";
}

export class Tray {
	// picks   Picks
	// parent  the element the tray is added to
	// active  () => whether the page shows the grid; the tray is hidden on other pages
	constructor({ picks, parent, active = () => true }) {
		this.picks = picks;
		this.parent = parent;
		this.active = active;
		if (!document.getElementById(STYLE_ID)) {
			const style = document.createElement("style");
			style.id = STYLE_ID;
			style.textContent = STYLE;
			document.head.appendChild(style);
		}
		this.element = document.createElement("div");
		this.element.className = "parts-tray";
		this.element.hidden = true;
		this.toggle = document.createElement("button");
		this.toggle.className = "btn btn-default btn-sm parts-tray-toggle";
		this.toggle.hidden = true;
		this.toggle.addEventListener("click", () => this.show());
		parent.appendChild(this.element);
		parent.appendChild(this.toggle);
		this.element.addEventListener("click", (event) => this.on_click(event));
		this.element.addEventListener("change", (event) => this.on_change(event));
		picks.on((change) => this.on_picks(change));
		frappe.router.on("change", () => this.render());
		this.render();
	}

	// A new pick opens the tray; the user can close it, and the picks stay.
	on_picks(change) {
		if (change.type === "qty") return this.mark_invalid();
		if (change.type === "add") this.hidden_by_user = false;
		this.render();
	}

	show() {
		this.hidden_by_user = false;
		this.render();
	}

	hide() {
		this.hidden_by_user = true;
		this.render();
	}

	render() {
		const picks = this.picks.list();
		const shown = picks.length > 0 && this.active();
		this.element.hidden = !shown || !!this.hidden_by_user;
		// Room beside the grid, so the tray does not cover its last columns.
		const was_open = this.parent.classList.contains("parts-tray-open");
		this.parent.classList.toggle("parts-tray-open", !this.element.hidden);
		if (was_open === this.element.hidden) window.dispatchEvent(new Event("resize"));
		this.toggle.hidden = !shown || !this.hidden_by_user;
		this.toggle.textContent = __("Picked ({0})", [picks.length]);
		this.element.innerHTML = `
			<div class="parts-tray__head">
				<span class="parts-tray__title">${__("Picked ({0})", [picks.length])}</span>
				<button class="btn btn-default btn-xs" data-action="clear">${__("Clear")}</button>
				<button class="btn btn-default btn-xs" data-action="hide" title="${__("Hide")}">&times;</button>
			</div>
			<div class="parts-tray__list">
				${picks.length ? picks.map((pick) => this.row_html(pick)).join("") : `<div class="parts-tray__empty">${__("Tick parts in the grid.")}</div>`}
			</div>`;
		this.mark_invalid();
	}

	row_html(pick) {
		return `
			<div class="parts-tray__row" data-item-code="${escape_html(pick.item_code)}">
				<div class="parts-tray__name"><b>${escape_html(pick.item_code)}</b> ${escape_html(pick.item_name)}</div>
				<input class="form-control input-xs parts-tray__qty" type="number" min="0" step="any" value="${escape_html(pick.qty)}"
					aria-label="${__("Qty")}">
				<span class="parts-tray__uom">${escape_html(pick.stock_uom)}</span>
				<div class="parts-tray__source">${escape_html(source_text(pick.source))}</div>
				<button class="parts-tray__remove" data-action="remove" title="${__("Remove")}">&times;</button>
			</div>`;
	}

	// A quantity of 0 or less is outlined; the order buttons refuse it.
	mark_invalid() {
		this.element.querySelectorAll(".parts-tray__row").forEach((row) => {
			const pick = this.picks.get(row.dataset.itemCode);
			row.querySelector(".parts-tray__qty").classList.toggle("invalid", !!pick && !(pick.qty > 0));
		});
	}

	on_click(event) {
		const button = event.target.closest("[data-action]");
		if (!button) return;
		const action = button.dataset.action;
		if (action === "clear") this.picks.clear();
		else if (action === "hide") this.hide();
		else if (action === "remove") this.picks.remove(button.closest(".parts-tray__row").dataset.itemCode);
	}

	on_change(event) {
		const input = event.target.closest(".parts-tray__qty");
		if (!input) return;
		const qty = input.value === "" ? NaN : Number(input.value);
		this.picks.set_qty(input.closest(".parts-tray__row").dataset.itemCode, qty);
	}
}
