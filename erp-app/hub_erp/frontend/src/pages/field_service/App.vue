<!-- License: MIT -->
<!-- Field Service's frame: no frame of its own, since the ERP's portal has the header, the side menu and the footer around it. The day tabs
are a row at the top of the job list, on every screen size. The screens are the job list (`/field-service`) and one job
(`/field-service/<job>`), by the router. A red bar shows when the browser is offline. One `main` holds the screens, so a screen adds no side
space of its own. -->
<template>
	<div class="text-ink-gray-9">
		<div v-if="offline" class="mb-3" role="alert" data-offline>
			<Alert theme="red" :title="__('No connection. Your changes are not saved.')" :primary-action="{ label: __('Retry'), onClick: retry }" />
		</div>

		<main class="w-full max-w-3xl"><RouterView /></main>
	</div>
</template>

<script setup>
import { Alert } from "frappe-ui";
import { provide } from "vue";
import { RouterView } from "vue-router";

import { __ } from "../../shared/i18n.js";
import { RELOADS } from "./lib/context.js";
import { useConnection } from "./lib/connection.js";

const { offline, reloads, retry } = useConnection();

provide(RELOADS, reloads);
</script>
