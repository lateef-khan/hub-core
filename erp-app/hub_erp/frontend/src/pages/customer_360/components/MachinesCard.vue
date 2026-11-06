<!-- License: MIT -->
<!-- "Machines": each unit with its coverage, the open work on it, one next step that opens a draft in its form, and a new
case on that unit. -->
<template>
	<section class="flex min-w-0 flex-col gap-3 rounded-xl border border-outline-gray-2 bg-surface-base p-4">
		<h2 class="text-base font-medium text-ink-gray-9">{{ __("Machines") }} ({{ data.machines.length }})</h2>
		<p v-if="!data.machines.length" class="text-sm text-ink-gray-5">{{ __("No machines.") }}</p>
		<div
			v-for="machine in machines"
			:key="machine.serial_no"
			class="flex flex-col gap-3 border-t border-outline-gray-2 pt-3 first-of-type:border-0 first-of-type:pt-0 sm:flex-row sm:items-start sm:justify-between"
			:data-machine="machine.serial_no"
		>
			<div class="flex min-w-0 flex-col gap-2">
				<div class="break-words">
					<a :href="host.formLink('Serial No', machine.serial_no)">{{ machine.serial_no }}</a>
					<span class="ms-2 text-ink-gray-5">{{ machine.item_name || machine.item_code }}</span>
				</div>
				<div class="flex flex-wrap gap-1.5">
					<Badge size="lg" :theme="machine.coverage.theme" :label="machine.coverage.text" :title="machine.coverage.title" />
					<a v-for="chip in machine.work" :key="chip.name" :href="host.formLink(chip.doctype, chip.name)">
						<Badge size="lg" :theme="chip.theme" :label="chip.text" />
					</a>
				</div>
			</div>
			<div class="flex flex-wrap gap-2 sm:shrink-0 sm:justify-end">
				<Button
					v-if="machine.label"
					variant="outline"
					:label="machine.label"
					:loading="busy === machine.serial_no"
					@click="take(machine)"
				/>
				<Button
					variant="outline"
					:label="__('New case on this serial')"
					@click="host.newCase(data.customer.name, machine.serial_no)"
				/>
			</div>
		</div>
	</section>
</template>

<script setup>
import { Badge, Button } from "frappe-ui";
import { computed, ref } from "vue";

import { useHost } from "../../../shared/host.js";
import { __ } from "../../../shared/i18n.js";
import { coverageChip, stepLabel, workChips } from "../lib/chips.js";
import { takeStep } from "../lib/steps.js";

const props = defineProps({ data: { type: Object, required: true } });
const host = useHost();
const busy = ref("");

const machines = computed(() =>
	props.data.machines.map((machine) => ({
		...machine,
		coverage: coverageChip(machine, __, host.formatDate),
		work: workChips(machine, __),
		label: stepLabel(machine.next, __),
	}))
);

// A step asks the server for a draft and opens it in its form; nothing is saved here.
async function take(machine) {
	if (busy.value) return;
	busy.value = machine.serial_no;
	try {
		await takeStep(machine.next, machine.serial_no, { call: host.xcall, open: host.openDraft });
	} finally {
		busy.value = "";
	}
}
</script>
