<!-- License: MIT -->
<!-- The button at the top of the sidebar (and of a phone's screen): the company's logo and name, and the person's name. It opens the
user menu: Apps (the staff screen first, then the other apps), Theme, and Log out. A person who is not a staff user (a contractor, in
a later release) has only Log out, as Frappe Helpdesk's customers do. -->
<template>
	<Dropdown :options="options" match-trigger-width>
		<template #default="{ open }">
			<button
				type="button"
				class="flex h-12 w-full items-center gap-2 rounded-md px-2 text-start duration-300 ease-in-out"
				:class="open ? 'bg-surface-elevation-2 shadow-sm' : 'hover:bg-surface-gray-3'"
				data-brand
			>
				<img v-if="boot.brand_logo" :src="boot.brand_logo" :alt="boot.brand_name" class="size-7 shrink-0 rounded-md object-cover" />
				<span class="flex min-w-0 flex-1 flex-col">
					<span class="truncate text-base-medium leading-tighter text-ink-gray-8">{{ boot.brand_name }}</span>
					<span class="mt-0.5 truncate text-sm leading-tighter text-ink-gray-6">{{ boot.full_name }}</span>
				</span>
				<span class="lucide-chevron-down size-4 text-ink-gray-7" />
			</button>
		</template>
	</Dropdown>
</template>

<script setup>
import { Dropdown } from "frappe-ui";
import { computed, h, onMounted, ref } from "vue";

import { useHost } from "../../../shared/host.js";
import { __ } from "../../../shared/i18n.js";
import { appRows } from "../lib/apps.js";
import { setTheme, THEMES, themeSetting } from "../lib/theme.js";

const SWITCH_THEME = "frappe.core.doctype.user.user.switch_theme";
const GET_APPS = "frappe.apps.get_apps";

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
</script>
