<!-- License: MIT -->
<!-- The page has two screens, by the Desk route: `my-visits` is the list and `my-visits/<task>` is one visit. -->
<template>
	<div class="mx-auto w-full max-w-xl px-3 py-3 text-ink-gray-9">
		<VisitView v-if="task" :key="task" :task="task" />
		<VisitList v-else />
	</div>
</template>

<script setup>
import { computed } from "vue";

import VisitList from "./components/VisitList.vue";
import VisitView from "./components/VisitView.vue";

const props = defineProps({ route: { type: Array, default: () => [] } });
const task = computed(() => props.route[0] || "");
</script>
