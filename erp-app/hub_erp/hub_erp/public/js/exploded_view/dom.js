// License: MIT
// Two small helpers to make DOM and SVG nodes. `h("div", {class: "x", onclick: fn}, child, ...)` skips null, undefined
// and false attributes and children, and `on...` attributes are listeners.
const SVG = "http://www.w3.org/2000/svg";

export function h(tag, attrs = {}, ...children) {
	const node = document.createElement(tag);
	for (const [name, value] of Object.entries(attrs)) {
		if (value === null || value === undefined || value === false) continue;
		if (name === "class") node.className = value;
		else if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
		else node.setAttribute(name, value === true ? "" : value);
	}
	node.append(...children.flat().filter((child) => child !== null && child !== undefined && child !== false));
	return node;
}

export function svg(tag, attrs, parent) {
	const node = document.createElementNS(SVG, tag);
	for (const [name, value] of Object.entries(attrs)) node.setAttribute(name, value);
	if (parent) parent.appendChild(node);
	return node;
}
