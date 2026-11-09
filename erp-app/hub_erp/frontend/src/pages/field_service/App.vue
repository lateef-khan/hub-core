<!-- License: MIT -->
<!-- Field Service's frame: no frame of its own, since ERPNext's portal has the header, the side menu and the footer around it. A contractor
user has a row of tabs at the top, Jobs, Purchase Orders and Invoices (a technician has Jobs only, so no row); the day tabs are a row at
the top of Jobs, on every screen size. The screens are the job list (`/field-service`), one job (`/field-service/<job>`), and for a contractor
user the orders, the invoices and one invoice, by the router. A red bar shows when the browser is offline. One `main` holds the
screens, so a screen adds no side space of its own. -->
<template>
	<div class="text-ink-gray-9">
		<div v-if="offline" class="mb-3" role="alert" data-offline>
			<Alert theme="red" :title="__('No connection. Your changes are not saved.')" :primary-action="{ label: __('Retry'), onClick: retry }" />
		</div>

		<div v-if="contractor && onTopScreen" class="mb-3 overflow-x-auto" data-places>
			<TabButtons :model-value="place" :options="places" @update:model-value="open" />
		</div>

		<main class="w-full max-w-3xl"><RouterView /></main>
	</div>
</template>

<script setup>
import { Alert, TabButtons } from "frappe-ui";
import { computed, provide } from "vue";
import { RouterView, useRoute, useRouter } from "vue-router";

import { useHost } from "../../shared/host.js";
import { __ } from "../../shared/i18n.js";
import { RELOADS } from "./lib/context.js";
import { useConnection } from "./lib/connection.js";
import { sectionOf, sections } from "./lib/sections.js";

const route = useRoute();
const router = useRouter();
const { offline, reloads, retry } = useConnection();
const contractor = Boolean(useHost().boot?.is_contractor);

// A contractor user's places. The row is on the screens of the places, not on one job or one invoice.
const places = sections().map(({ name, label }) => ({ value: name, label }));
const place = computed(() => sectionOf(route.name));
const onTopScreen = computed(() => places.some((item) => item.value === route.name));
const open = (name) => router.push({ name });

provide(RELOADS, reloads);
</script>
