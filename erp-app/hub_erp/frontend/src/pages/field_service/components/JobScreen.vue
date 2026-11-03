<!-- License: MIT -->
<!-- One job: a contractor user's screen (`ContractorJob`) or a technician's (`JobView`). The page's Python says which in the boot data
(`is_contractor`), and the calls the screen makes follow it (lib/page_options.js). -->
<template>
	<ContractorJob v-if="host.boot?.is_contractor" :task="task" />
	<JobView v-else :task="task" />
</template>

<script setup>
import { useHost } from "../../../shared/host.js";
import ContractorJob from "./ContractorJob.vue";
import JobView from "./JobView.vue";

defineProps({ task: { type: String, required: true } });
const host = useHost();
</script>
