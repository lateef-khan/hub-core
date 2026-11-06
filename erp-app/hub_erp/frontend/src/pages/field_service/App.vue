<!-- License: MIT -->
<!-- Field Service's frame, the Office inbox look. On a computer: frappe-ui's DesktopShell with a Sidebar (the brand and user menu, then
Jobs). On a phone: MobileShell with the brand and user menu at the top and the day tabs in the bottom bar (MobileNav). Both have one
`main` around the screens, with the page's side space (12 px, as the brand button's text has), so a screen adds none of its own. The two screens
are the job list (`/field-service`) and one job (`/field-service/<job>`), by the router. A red bar shows when the browser is offline. -->
<template>
	<div class="h-dvh w-full bg-surface-base text-ink-gray-9">
		<div v-if="offline" class="fixed inset-x-0 top-0 z-50" role="alert" data-offline>
			<Alert theme="red" :title="__('No connection. Your changes are not saved.')" :primary-action="{ label: __('Retry'), onClick: retry }" />
		</div>

		<DesktopShell v-if="desktop">
			<template #sidebar>
				<Sidebar :collapsible="false" :aria-label="__('Field Service')">
					<div class="px-1 pt-1"><BrandMenu /></div>
					<div class="mt-2 space-y-0.5 px-2">
						<SidebarItem :label="__('Jobs')" icon="lucide-wrench" :active="true" :route="{ name: 'jobs' }" />
					</div>
				</Sidebar>
			</template>
			<main class="mx-auto w-full max-w-3xl px-3 py-3"><RouterView /></main>
		</DesktopShell>

		<MobileShell v-else>
			<div class="border-b border-outline-gray-2 px-1"><BrandMenu /></div>
			<main class="mx-auto w-full max-w-3xl px-3 py-3"><RouterView /></main>
			<template #nav>
				<MobileNav v-if="onList">
					<MobileNavItem
						v-for="item in tabs"
						:key="item.value"
						:label="item.short"
						:icon="item.icon"
						:route="{ name: 'jobs', query: { ...route.query, tab: item.value } }"
						:active="item.value === tab"
					/>
				</MobileNav>
			</template>
		</MobileShell>
	</div>
</template>

<script setup>
import { Alert, DesktopShell, MobileNav, MobileNavItem, MobileShell, Sidebar, SidebarItem } from "frappe-ui";
import { computed, provide } from "vue";
import { RouterView, useRoute } from "vue-router";

import { useHost } from "../../shared/host.js";
import { __ } from "../../shared/i18n.js";
import BrandMenu from "./components/BrandMenu.vue";
import { DESKTOP, RELOADS } from "./lib/context.js";
import { useConnection } from "./lib/connection.js";
import { jobTabs, tabOf } from "./lib/tabs.js";
import { useDesktop } from "./lib/use_desktop.js";

const route = useRoute();
const desktop = useDesktop();
const { offline, reloads, retry } = useConnection();
const contractor = Boolean(useHost().boot?.is_contractor);
const tabs = jobTabs(contractor);

const onList = computed(() => route.name === "jobs");
const tab = computed(() => tabOf(route.query.tab, contractor));

provide(DESKTOP, desktop);
provide(RELOADS, reloads);
</script>
