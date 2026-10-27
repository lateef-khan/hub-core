import { describe, expect, it } from "vitest";
import { VIEW_DRAWING, VIEW_LIST, linesOf, lineText, quotable, quoteOf, startView, totalsText } from "../picker.js";

const money = (amount) => `$${amount.toFixed(2)}`;

describe("startView", () => {
	const views = [{ view: "EV-1", title: "T85 Treadmill" }];

	it("opens with the drawing when the model has one and the user never chose", () => {
		expect(startView(views, undefined)).toBe(VIEW_DRAWING);
	});

	it("opens with the list when the user last chose the list", () => {
		expect(startView(views, VIEW_LIST)).toBe(VIEW_LIST);
	});

	it("opens with the drawing when the user last chose it", () => {
		expect(startView(views, VIEW_DRAWING)).toBe(VIEW_DRAWING);
	});

	it("is the list when the model has no drawing, whatever the user chose", () => {
		expect(startView([], VIEW_DRAWING)).toBe(VIEW_LIST);
		expect(startView([], undefined)).toBe(VIEW_LIST);
	});
});

describe("the lines the server prices", () => {
	const picks = [
		{ item_code: "P-BELT", item_name: "Running belt T85", qty: 1, stock_uom: "Nos", source: { bom: "BOM-1" } },
		{ item_code: "P-KEY", item_name: "Safety key", qty: 0, stock_uom: "Nos", source: {} },
		{ item_code: "P-LUBE", item_name: "Belt lubricant", qty: NaN, stock_uom: "Nos", source: {} },
	];

	it("leaves out a pick whose quantity is not more than 0", () => {
		expect(quotable(picks).map((pick) => pick.item_code)).toEqual(["P-BELT"]);
	});

	it("sends only the item code and the quantity", () => {
		expect(linesOf(quotable(picks))).toEqual([{ item_code: "P-BELT", qty: 1 }]);
	});
});

describe("what the tray says of a line", () => {
	it("says covered, with the amount the customer pays, for a covered line", () => {
		expect(lineText({ covered: true, amount: 0 }, money)).toBe("covered · $0.00");
	});

	it("says charged, with the amount, for a line the customer pays", () => {
		expect(lineText({ covered: false, amount: 12 }, money)).toBe("charged · $12.00");
	});

	it("is read by item code from the server's answer", () => {
		const answer = {
			currency: "USD",
			lines: [
				{ item_code: "P-BELT", covered: true, amount: 0, cost: 60 },
				{ item_code: "P-KEY", covered: false, amount: 12, cost: 5 },
			],
		};
		expect(quoteOf(answer).currency).toBe("USD");
		expect(quoteOf(answer).lines["P-KEY"]).toEqual({ item_code: "P-KEY", covered: false, amount: 12, cost: 5 });
	});
});

describe("the dialog's totals", () => {
	it("says what the warranty pays and what the customer pays", () => {
		expect(totalsText({ warranty_cost: 60, customer_pays: 0 }, money)).toBe("Warranty cost $60.00 · Customer pays $0.00");
	});
});
