<!-- License: MIT -->
<!-- The coverage of a unit, one row per component in the server's order (the covered ones first). An ended row is grey. -->
<template>
	<List v-if="shown.length" :columns="COLUMNS">
		<ListHeader>
			<ListHeaderCell>{{ __("Component") }}</ListHeaderCell>
			<ListHeaderCell>{{ __("Covered until") }}</ListHeaderCell>
			<ListHeaderCell>{{ __("Days left") }}</ListHeaderCell>
			<ListHeaderCell>{{ __("Status") }}</ListHeaderCell>
		</ListHeader>
		<ListRows :items="shown" :row-key="(_row, index) => String(index)" v-slot="{ item }">
			<ListRow>
				<ListCell :class="cellClass(item)"><span class="truncate" :class="{ 'font-medium': !item.ended }">{{ item.component }}</span></ListCell>
				<ListCell :class="cellClass(item)">{{ item.until }}</ListCell>
				<ListCell :class="cellClass(item)">{{ item.daysLeft }}</ListCell>
				<ListCell :class="cellClass(item)"><Badge :theme="item.badge.theme" :label="item.badge.label" /></ListCell>
			</ListRow>
		</ListRows>
	</List>
</template>

<script setup>
import { Badge } from "frappe-ui";
import { List, ListCell, ListHeader, ListHeaderCell, ListRow, ListRows } from "frappe-ui/list";
import { computed } from "vue";

import { useHost } from "../../shared/host.js";
import { __ } from "../../shared/i18n.js";
import { coverageRows } from "./lib/rows.js";

// The component takes what is left, so a long name is cut on a phone; a date, a number of days and a badge have a width of their own.
const COLUMNS = ["minmax(0,1fr)", "7rem", "5.5rem", "5.5rem"];

// The row's look is on its cells: the built ListRow does not pass a class on to its element.
const cellClass = (item) => ["h-9", item.ended ? "text-ink-gray-4" : "text-ink-gray-8"];

const props = defineProps({ rows: { type: Array, required: true } });
const host = useHost();
const shown = computed(() => coverageRows(props.rows, __, host.formatDate, host.formatNumber));
</script>
