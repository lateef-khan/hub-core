<!-- License: MIT -->
<!-- Parts and labor of a visit's claim: covered (green) or not (gray). Nothing for a visit that has no claim. -->
<template>
	<div v-if="chips.length" class="flex flex-wrap gap-1">
		<Badge v-for="chip in chips" :key="chip.label" :theme="chip.theme" :label="chip.label" />
	</div>
</template>

<script setup>
import { Badge } from "frappe-ui";
import { computed } from "vue";

import { coverageChips } from "../lib/visit.js";

const props = defineProps({ visit: { type: Object, required: true } });
const chips = computed(() => coverageChips(props.visit));
</script>
