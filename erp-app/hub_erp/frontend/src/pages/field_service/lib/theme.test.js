import { describe, expect, it, vi } from "vitest";

import { followDevice, resolveTheme, setTheme, themeSetting } from "./theme.js";

const device = (dark) => {
	const listeners = [];
	return {
		matchMedia: () => ({
			matches: dark.value,
			addEventListener: (_event, listener) => listeners.push(listener),
			removeEventListener: () => listeners.splice(0),
		}),
		change: () => listeners.forEach((listener) => listener()),
	};
};

describe("the theme", () => {
	it("is the setting itself for Light and Dark, and the device's for Automatic", () => {
		expect(resolveTheme("Light", true)).toBe("light");
		expect(resolveTheme("Dark", false)).toBe("dark");
		expect(resolveTheme("Automatic", true)).toBe("dark");
		expect(resolveTheme("Automatic", false)).toBe("light");
	});

	it("is Light for a setting Frappe does not have, as Desk treats it", () => {
		expect(resolveTheme(undefined, true)).toBe("light");
		expect(resolveTheme("Sepia", true)).toBe("light");
	});

	it("is written on the page the way Desk writes it: the mode, and the theme frappe-ui's colors follow", () => {
		const root = document.createElement("html");
		const dark = { value: true };

		setTheme("Automatic", { root, matchMedia: device(dark).matchMedia });

		expect(root.getAttribute("data-theme-mode")).toBe("automatic");
		expect(root.getAttribute("data-theme")).toBe("dark");
		expect(themeSetting.value).toBe("Automatic");
	});

	it("follows the device while it is Automatic, and not when it is a fixed theme", () => {
		const root = document.createElement("html");
		const dark = { value: false };
		const phone = device(dark);
		setTheme("Automatic", { root, matchMedia: phone.matchMedia });
		const stop = followDevice({ root, matchMedia: phone.matchMedia });

		dark.value = true;
		phone.change();
		expect(root.getAttribute("data-theme")).toBe("dark");

		setTheme("Light", { root, matchMedia: phone.matchMedia });
		dark.value = false;
		phone.change();
		dark.value = true;
		phone.change();
		expect(root.getAttribute("data-theme")).toBe("light");
		stop();
	});
});
