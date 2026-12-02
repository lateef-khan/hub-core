<!-- License: MIT -->
<!-- The frame of the Purchase Orders and Purchase Invoices pages: none of its own, since the ERP's portal has the header, the side menu and
the footer around it. The screens are the orders, the invoices and one order or one invoice, by the router. A red bar shows when the
browser is offline. -->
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
import { RELOADS } from "../field_service/lib/context.js";
import { useConnection } from "../field_service/lib/connection.js";

const { offline, reloads, retry } = useConnection();

provide(RELOADS, reloads);
</script>
