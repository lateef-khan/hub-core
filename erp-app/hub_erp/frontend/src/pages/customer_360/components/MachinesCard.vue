<!-- License: MIT -->
<!-- "Machines": each unit with its coverage, the open work on it, one next step that opens a draft in its form, and a new
case on that unit. The units come a page at a time (`machines_page`) as the card is scrolled, in the shared virtual list
(shared/virtual_list.js), which draws the units on screen and asks for the next page before the end. The first page and the
count of all units come with the summary (`get`). -->
<template>
	<section class="flex min-w-0 flex-col gap-3 rounded-xl border border-outline-gray-2 bg-surface-base p-4">
		<h2 class="text-base font-medium text-ink-gray-9">{{ __("Machines") }} ({{ paged.total.value }})</h2>
		<p v-if="!machines.length" class="text-sm text-ink-gray-5">{{ __("No machines.") }}</p>
		<VirtualList
			v-else
			scroll="self"
			class="max-h-96 overflow-y-auto"
			data-list="machines"
			:items="machines"
			:item-key="(machine) => machine.serial_no"
			:row-height="ROW_HEIGHT"
			:has-more="paged.hasMore.value"
			:busy="paged.busy.value"
			:failed="paged.failed.value"
			@more="paged.more"
		>
			<template #default="{ rows, totalSize, measure }">
				<div class="relative" :style="{ height: totalSize + 'px' }">
					<div
						v-for="row in rows"
						:key="row.key"
						:ref="measure"
						:data-index="row.index"
						class="absolute inset-x-0 top-0"
						:style="{ transform: `translateY(${row.start}px)` }"
					>
						<div
							v-if="row.item"
							class="flex flex-col gap-3 pb-3 sm:flex-row sm:items-start sm:justify-between"
							:class="row.index ? 'border-t border-outline-gray-2 pt-3' : ''"
							:data-machine="row.item.serial_no"
						>
							<div class="flex min-w-0 flex-col gap-2">
								<div class="break-words">
									<a :href="host.formLink('Serial No', row.item.serial_no)">{{ row.item.serial_no }}</a>
									<span class="ms-2 text-ink-gray-5">{{ row.item.item_name || row.item.item_code }}</span>
								</div>
								<div class="flex flex-wrap gap-1.5">
									<Badge size="lg" :theme="row.item.coverage.theme" :label="row.item.coverage.text" :title="row.item.coverage.title" />
									<a v-for="chip in row.item.work" :key="chip.name" :href="host.formLink(chip.doctype, chip.name)">
										<Badge size="lg" :theme="chip.theme" :label="chip.text" />
									</a>
								</div>
							</div>
							<div class="flex flex-wrap gap-2 sm:shrink-0 sm:justify-end">
								<Button
									v-if="row.item.label"
									variant="outline"
									:label="row.item.label"
									:loading="busy === row.item.serial_no"
									@click="take(row.item)"
								/>
								<Button
									variant="outline"
									:label="__('New case on this serial')"
									@click="host.newCase(data.customer.name, row.item.serial_no)"
								/>
							</div>
						</div>
						<Skeleton v-else-if="!paged.failed.value" class="h-20 w-full rounded-lg" data-more />
					</div>
				</div>
			</template>
		</VirtualList>
		<Alert
			v-if="paged.failed.value"
			theme="red"
			:title="__('More machines did not load.')"
			:primary-action="{ label: __('Try again'), onClick: paged.more }"
		/>
	</section>
</template>

<script setup>
import { Alert, Badge, Button, Skeleton } from "frappe-ui";
import { computed, ref } from "vue";

import { useHost } from "../../../shared/host.js";
import { __ } from "../../../shared/i18n.js";
import { VirtualList } from "../../../shared/virtual_list.js";
import { coverageChip, stepLabel, workChips } from "../lib/chips.js";
import { usePagedList } from "../lib/paged_list.js";
import { takeStep } from "../lib/steps.js";

const props = defineProps({ data: { type: Object, required: true } });
const host = useHost();
const busy = ref("");

// A unit is about this high until it is drawn and measured.
const ROW_HEIGHT = 96;

const paged = usePagedList((start) => host.call("machines_page", { customer: props.data.customer.name, start }), (machine) => machine.serial_no);
paged.first(props.data.machines);

const machines = computed(() =>
	paged.rows.value.map((machine) => ({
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
