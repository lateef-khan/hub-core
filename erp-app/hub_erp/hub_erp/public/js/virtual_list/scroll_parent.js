// License: MIT
// The element a list inside a page scrolls in: the nearest ancestor that scrolls up and down. A list that scrolls in itself does
// not need it.

const SCROLLS = /auto|scroll|overlay/;

export function scrollParent(element) {
	for (let parent = element.parentElement; parent; parent = parent.parentElement) {
		if (SCROLLS.test(getComputedStyle(parent).overflowY)) return parent;
	}

	return null;
}
