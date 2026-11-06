<!-- License: MIT -->
<!-- Field Service's frame, the Office inbox look. On a computer: frappe-ui's DesktopShell with a Sidebar (the brand and user menu, then
Jobs; a contractor user also has Purchase Orders and Invoices). On a phone: MobileShell with the brand and user menu at the top and the
day tabs in the bottom bar (MobileNav). A contractor user's phone has no brand button at the top: its bottom bar is Jobs, Orders,
Invoices and More (the user menu), and the day tabs are a row at the top of Jobs. The screens are the job list (`/field-service`), one
job (`/field-service/<job>`), and for a contractor user the orders, the invoices, one invoice and More, by the router. A red bar shows
when the browser is offline. Every layout has one `main` around the screens, with the page's side space (12 px, as the brand
button's text has), so a screen adds none of its own. -->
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
						<SidebarItem
							v-for="item in sideItems"
							:key="item.name"
							:label="item.label"
							:icon="item.icon"
							:active="item.name === place"
							:route="{ name: item.name }"
						/>
					</div>
				</Sidebar>
			</template>
			<main class="mx-auto w-full max-w-3xl px-3 py-3"><RouterView /></main>
		</DesktopShell>

		<MobileShell v-else>
			<div v-if="!contractor" class="border-b border-outline-gray-2 px-1"><BrandMenu /></div>
			<main class="mx-auto w-full max-w-3xl px-3 py-3"><RouterView /></main>
			<template #nav>
				<MobileNav v-if="contractor && onTopScreen" data-places>
					<MobileNavItem
						v-for="item in places"
						:key="item.name"
						:label="item.short"
						:icon="item.icon"
						:route="{ name: item.name }"
						:active="item.name === place"
					/>
				</MobileNav>
				<MobileNav v-else-if="!contractor && onList">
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
import { sectionOf, sections } from "./lib/sections.js";
import { jobTabs, tabOf } from "./lib/tabs.js";
import { useDesktop } from "./lib/use_desktop.js";

const route = useRoute();
const desktop = useDesktop();
const { offline, reloads, retry } = useConnection();
const contractor = Boolean(useHost().boot?.is_contractor);
const tabs = jobTabs(contractor);

const onList = computed(() => route.name === "jobs");
// A contractor user's places. The side menu has no More: the brand button holds the user menu there.
const places = sections();
const sideItems = contractor ? places.filter((item) => !item.phoneOnly) : places.slice(0, 1);
const place = computed(() => sectionOf(route.name));
// The bottom bar is on the screens of the places, not on one job or one invoice.
const onTopScreen = computed(() => places.some((item) => item.name === route.name));
const tab = computed(() => tabOf(route.query.tab, contractor));

provide(DESKTOP, desktop);
provide(RELOADS, reloads);
</script>
