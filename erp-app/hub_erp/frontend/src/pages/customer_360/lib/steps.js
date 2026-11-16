// License: MIT
// The next step of a unit. Both steps ask the server for a draft and open it in its form; the page never saves or submits.

const CLAIM = "hub_erp.service.claims.make_warranty_claim";
const RMA = "hub_erp.service.rma.actions.make_rma";

// The server method and its arguments for a step (`customer_360.next_step`) of the unit `serialNo`.
export function stepRequest(step, serialNo) {
	if (step.action === "make_claim") return { method: CLAIM, args: { source_name: step.issue } };
	if (step.action === "start_rma") return { method: RMA, args: { source_doctype: "Serial No", source_name: serialNo } };
	throw new Error(`Unknown step: ${step.action}`);
}

// Asks for the draft and hands it to `open`. `call` is the host's `xcall` (the one door to the server).
export function takeStep(step, serialNo, { call, open }) {
	const { method, args } = stepRequest(step, serialNo);
	return call(method, args).then(open);
}
