// License: MIT
// The rows of the user menu: Apps (the staff screen first, then the other apps), Theme (Light, Dark, Automatic) and Log out. A person
// who is not a desk user has only Log out, as Frappe Helpdesk's customers do. The brand button at the top of the page (BrandMenu) shows
// them as a dropdown, and a contractor user's phone shows them on its More screen (MorePage).
import { computed, h, onMounted, ref } from "vue";

import { useHost } from "../../../shared/host.js";
import { __ } from "../../../shared/i18n.js";
import { appRows } from "./apps.js";
import { setTheme, THEMES, themeSetting } from "./theme.js";

const SWITCH_THEME = "frappe.core.doctype.user.user.switch_theme";
const GET_APPS = "frappe.apps.get_apps";

export function useUserMenu() {
	const host = useHost();
	const boot = host.boot;
	const apps = ref([boot.desk]);

	const logoOf = (src) => () => h("img", { src, class: "size-4 rounded-sm object-cover" });

	const appsOption = computed(() => ({
		label: __("Apps"),
		icon: "lucide-layout-grid",
		submenu: apps.value.map((app) => ({
			label: app.title,
			icon: app.logo ? logoOf(app.logo) : null,
			// The same tab, as Helpdesk and CRM do.
			onClick: () => host.go(app.route),
		})),
	}));

	const themeOption = computed(() => ({
		label: __("Theme"),
		icon: "lucide-sun-moon",
		submenu: THEMES.map((theme) => ({
			label: __(theme),
			selected: themeSetting.value === theme,
			onClick: () => chooseTheme(theme),
		})),
	}));

	const options = computed(() => [
		...(boot.is_desk_user ? [appsOption.value, themeOption.value] : []),
		{ label: __("Log out"), icon: "lucide-log-out", onClick: logOut },
	]);

	// The page changes at once and Frappe's own user setting follows, so Desk shows the same theme next time. A refused change goes back.
	async function chooseTheme(theme) {
		const before = themeSetting.value;
		setTheme(theme);
		try {
			await host.request(SWITCH_THEME, { theme });
		} catch {
			setTheme(before);
		}
	}

	async function logOut() {
		await host.request("logout");
		host.go("/login");
	}

	onMounted(async () => {
		if (!boot.is_desk_user) return;
		try {
			apps.value = appRows(boot.desk, await host.request(GET_APPS));
		} catch {
			// The staff screen's row stays, so the way back is never lost.
		}
	});

	return { options };
}
