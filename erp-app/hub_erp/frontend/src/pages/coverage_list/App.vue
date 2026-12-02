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
				<ListCell :class="[cellClass(item), 'whitespace-nowrap']">{{ item.until }}</ListCell>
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

// The component takes what is left but never less than 5rem, so on a phone a long name is cut short, not gone.
// "Covered until" is 6.5rem: a date such as 11-22-2028 is up to about 5.5rem in this font, and its cells do not wrap, so the
// date stays on one line. (A row is its own grid, so a content-sized track would not line up across rows.) The other two are
// only as wide as their header and a badge need. On the narrowest phones the list scrolls sideways.
const COLUMNS = ["minmax(5rem,1fr)", "6.5rem", "3.75rem", "4rem"];

// The row's look is on its cells: the built ListRow does not pass a class on to its element.
const cellClass = (item) => ["h-9", item.ended ? "text-ink-gray-4" : "text-ink-gray-8"];

const props = defineProps({ rows: { type: Array, required: true } });
const host = useHost();
const shown = computed(() => coverageRows(props.rows, __, host.formatDate, host.formatNumber));
</script>
