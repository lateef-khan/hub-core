<!-- License: MIT -->
<!-- One job run, in a drawer at the side of the page: the table stays in view, and the up and down arrow keys step to the
run above or below (App.vue). Only the error's type is shown: its message is never recorded (docs/erp-app/traces.md,
"The allow-list"). A failed run links to the Error Log list near its time. -->
<template>
	<aside
		class="fixed bottom-0 right-0 top-12 z-20 flex w-[28rem] max-w-full flex-col rounded-l-7 border-l border-outline-gray-2 bg-surface-base shadow-xl"
		:aria-label="__('Job run')"
		data-run-drawer
	>
		<div class="flex items-start gap-2 border-b border-outline-gray-2 p-4">
			<div class="min-w-0 flex-1">
				<h2 class="break-all text-lg font-semibold text-ink-gray-9">{{ run.operation }}</h2>
				<p class="mt-1 text-sm tabular-nums text-ink-gray-5">{{ longMoment(run.started) }}</p>
				<div class="mt-2 flex flex-wrap gap-1.5">
					<Badge :theme="run.failed ? 'red' : 'green'" :label="run.failed ? __('Failed') : __('OK')" />
					<Badge :theme="run.scheduled ? 'gray' : 'blue'" :label="run.scheduled ? __('Scheduler') : __('Enqueued')" />
				</div>
			</div>
			<Button variant="ghost" icon="lucide-x" :aria-label="__('Close')" @click="emit('close')" />
		</div>

		<div class="flex-1 space-y-5 overflow-y-auto p-4">
			<section v-if="run.failed" class="rounded-lg bg-surface-red-1 p-3 text-base text-ink-red-4" data-run-error>
				<p class="font-semibold">{{ run.error_type || __("Unknown error") }}</p>
				<p class="mt-1 text-ink-gray-8">
					{{ failedItem ? __("Item {0} of the run failed with {1}.", [failedItem.number, failedItem.error_type || __("an error")]) : "" }}
					{{ __("The message is not recorded. For the full traceback, open the Error Log near this time.") }}
				</p>
				<Button class="mt-2" :label="__('Error Log near {0}', [shortTime(run.started)])" icon-right="lucide-arrow-up-right" @click="emit('error-log')" />
			</section>

			<dl class="grid grid-cols-[8rem_1fr] gap-y-1.5 text-base">
				<dt class="text-ink-gray-5">{{ __("Duration") }}</dt>
				<dd class="tabular-nums text-ink-gray-9">{{ duration(run.duration_us) }}</dd>
				<dt class="text-ink-gray-5">{{ __("Wait in queue") }}</dt>
				<dd class="tabular-nums text-ink-gray-9">{{ duration(run.wait_us) }}</dd>
				<dt class="text-ink-gray-5">{{ __("Service") }}</dt>
				<dd class="text-ink-gray-9">{{ service }}</dd>
				<dt class="text-ink-gray-5">{{ __("Trace id") }}</dt>
				<dd class="break-all font-mono text-sm text-ink-gray-9">{{ run.trace_id }}</dd>
			</dl>

			<section v-if="items.length">
				<h3 class="mb-2 flex items-center gap-2 text-base font-medium text-ink-gray-9">
					{{ __("Items ({0})", [items.length]) }}
					<Badge v-if="failedCount" theme="red" :label="__('{0} failed', [failedCount])" />
				</h3>
				<ol class="space-y-1 text-sm">
					<li v-for="item in items" :key="item.span_id" class="grid grid-cols-[minmax(0,10rem)_1fr_3.5rem] items-center gap-2">
						<span class="truncate text-ink-gray-8" :title="item.name">
							{{ item.number }}. {{ splitName(item.name).short }}
							<span v-if="item.status_code === 2" class="text-ink-red-4">{{ item.error_type }}</span>
						</span>
						<span class="relative h-2 rounded bg-surface-gray-2">
							<span
								class="absolute inset-y-0 rounded"
								:class="item.status_code === 2 ? 'bg-surface-red-5' : 'bg-surface-blue-2'"
								:style="item.bar"
							/>
						</span>
						<span class="text-right tabular-nums text-ink-gray-5">{{ duration((item.ended - item.started) * 1000) }}</span>
					</li>
				</ol>
			</section>

			<section v-if="attributes.length">
				<h3 class="mb-2 text-base font-medium text-ink-gray-9">{{ __("All attributes of the run") }}</h3>
				<dl class="divide-y divide-outline-gray-1 text-sm">
					<div v-for="[key, value] in attributes" :key="key" class="grid grid-cols-[minmax(0,1fr)_minmax(0,1fr)] gap-2 py-1.5">
						<dt class="break-all text-ink-gray-6">{{ key }}</dt>
						<dd class="break-all text-ink-gray-9">{{ value }}</dd>
					</div>
				</dl>
			</section>
		</div>
	</aside>
</template>

<script setup>
import { Badge, Button } from "frappe-ui";
import { computed } from "vue";

import { __ } from "../../../shared/i18n.js";
import { duration, longMoment, splitName } from "../lib/format.js";

const props = defineProps({
	// The run's row of the table (duck.js `runs`).
	run: { type: Object, required: true },
	// Every span of the run (duck.js `run`): the run's own span, then its items.
	spans: { type: Array, default: () => [] },
});
const emit = defineEmits(["close", "error-log"]);

const root = computed(() => props.spans.find((span) => !span.parent_span_id));

// Each item with its number and its bar on the run's time line.
const items = computed(() => {
	const start = props.run.started;
	const length = Math.max(props.run.ended - start, 1);
	return props.spans
		.filter((span) => span.parent_span_id)
		.map((span, index) => {
			const left = Math.min(100, Math.max(0, ((span.started - start) / length) * 100));
			const width = Math.max(1, Math.min(100 - left, ((span.ended - span.started) / length) * 100));
			return { ...span, number: index + 1, bar: { left: `${left}%`, width: `${width}%` } };
		});
});
const failedCount = computed(() => items.value.filter((item) => item.status_code === 2).length);
const failedItem = computed(() => items.value.find((item) => item.status_code === 2));
const attributes = computed(() => Object.entries(root.value?.attributes ?? {}).sort(([a], [b]) => a.localeCompare(b)));
const service = computed(() =>
	[[props.run.service_name, props.run.service_version].filter(Boolean).join(" "), props.run.service_namespace, props.run.deployment_environment_name]
		.filter(Boolean)
		.join(" · ")
);

function shortTime(ms) {
	return new Intl.DateTimeFormat(undefined, { hour: "2-digit", minute: "2-digit" }).format(ms);
}
</script>
