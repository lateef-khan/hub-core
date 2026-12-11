<!-- License: MIT -->
<!-- The line under each found row: the value of the row that matched, or the document that points at it, then how many more. One
     app for the whole list: each row's text goes into the empty line the list page put under that row. -->
<template>
	<Teleport v-for="row in lines" :key="row.key" :to="row.target">
		<span class="inline-flex items-center gap-1.5 text-sm text-ink-gray-5">
			<template v-for="(part, index) in row.parts" :key="index">
				<span v-if="part.value" class="inline-flex items-center gap-1">
					<Badge theme="green" :label="__('Matched')" />
					<span class="truncate text-ink-gray-7">{{ part.value }}</span>
				</span>
				<span v-else class="inline-flex items-center gap-1">
					{{ __("via") }}
					<Badge theme="blue" :label="__(part.doctype)" />
					<a class="text-ink-gray-7 underline" :href="host.formLink(part.doctype, part.name)" @click.stop>{{ part.name }}</a>
				</span>
			</template>
			<span v-if="row.more">{{ __("+{0} more", [row.more]) }}</span>
		</span>
	</Teleport>
</template>

<script setup>
import { Badge } from "frappe-ui";
import { computed } from "vue";

import { useHost } from "../../shared/host.js";
import { __ } from "../../shared/i18n.js";
import { shownReasons } from "./lib/reasons.js";

const props = defineProps({ rows: { type: Array, required: true } });
const host = useHost();
const lines = computed(() => props.rows.map((row, key) => ({ key, target: row.target, ...shownReasons(row.reasons) })));
</script>
