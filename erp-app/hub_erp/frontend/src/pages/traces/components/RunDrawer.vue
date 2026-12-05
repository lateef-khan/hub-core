<!-- License: MIT -->
<!-- One job run or API call, in a drawer at the side of the page: the table stays in view, and the up and down arrow keys
step to the row above or below (App.vue). Only the error's type is shown: its message is never recorded
(docs/erp-app/traces.md, "The allow-list"). A failed run or call links to its Error Log, by the framework's request id.
A call says what is never stored of it. It ends where the page ends: at the Desk's Ask AI panel when that is open
(`--hub-page-right`, hub_erp/public/css/ask_ai.css). -->
<template>
	<aside
		class="fixed bottom-0 right-[var(--hub-page-right,0px)] top-12 z-20 flex w-[28rem] max-w-[calc(100vw-var(--hub-page-right,0px))] flex-col rounded-l-7 border-l border-outline-gray-2 bg-surface-base shadow-xl"
		:aria-label="isCall ? __('API call') : __('Job run')"
		data-run-drawer
	>
		<div class="flex items-start gap-2 border-b border-outline-gray-2 p-4">
			<div class="min-w-0 flex-1">
				<h2 class="break-all text-lg font-semibold text-ink-gray-9">{{ run.operation }}</h2>
				<p class="mt-1 text-sm tabular-nums text-ink-gray-5">{{ longMoment(run.started) }}</p>
				<div class="mt-2 flex flex-wrap gap-1.5">
					<Badge :theme="run.failed ? 'red' : 'green'" :label="run.failed ? __('Failed') : __('OK')" />
					<Badge theme="gray" :label="isCall ? __('API call') : __('Job run')" />
					<Badge :theme="isCall ? 'blue' : 'gray'" :label="startedByLabel(run.started_by)" />
				</div>
			</div>
			<Button variant="ghost" icon="lucide-x" :aria-label="__('Close')" @click="emit('close')" />
		</div>

		<div class="flex-1 space-y-5 overflow-y-auto p-4">
			<section v-if="run.failed" class="rounded-lg bg-surface-red-1 p-3 text-base text-ink-red-4" data-run-error>
				<p class="font-semibold">{{ run.error_type || __("Unknown error") }}</p>
				<p class="mt-1 text-ink-gray-8">
					{{ failedItem ? __("Item {0} failed with {1}.", [failedItem.number, failedItem.error_type || __("an error")]) : "" }}
					{{ __("The message is not recorded. The Error Log the framework wrote for it, if any, holds the full traceback.") }}
				</p>
				<Button
					v-if="errorLogId(run)"
					class="mt-2"
					:label="isCall ? __('Error Log of this call') : __('Error Log of this run')"
					icon-right="lucide-arrow-up-right"
					data-error-log
					@click="emit('error-log', errorLogId(run))"
				/>
			</section>

			<dl class="grid grid-cols-[8rem_1fr] gap-y-1.5 text-base">
				<template v-if="isCall">
					<dt class="text-ink-gray-5">{{ __("Request") }}</dt>
					<dd class="break-all text-ink-gray-9">{{ [run.http_method, run.http_route].filter(Boolean).join(" ") }}</dd>
					<dt class="text-ink-gray-5">{{ __("Answer") }}</dt>
					<dd class="tabular-nums text-ink-gray-9" data-answer>{{ answer }}</dd>
				</template>
				<dt class="text-ink-gray-5">{{ __("Duration") }}</dt>
				<dd class="tabular-nums text-ink-gray-9">{{ duration(run.duration_us) }}</dd>
				<template v-if="!isCall">
					<dt class="text-ink-gray-5">{{ __("Wait in queue") }}</dt>
					<dd class="tabular-nums text-ink-gray-9">{{ duration(run.wait_us) }}</dd>
				</template>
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
				<h3 class="mb-2 text-base font-medium text-ink-gray-9">{{ isCall ? __("All attributes of the call") : __("All attributes of the run") }}</h3>
				<dl class="divide-y divide-outline-gray-1 text-sm">
					<div v-for="[key, value] in attributes" :key="key" class="grid grid-cols-[minmax(0,1fr)_minmax(0,1fr)] gap-2 py-1.5">
						<dt class="break-all text-ink-gray-6">{{ key }}</dt>
						<dd class="break-all text-ink-gray-9">{{ value }}</dd>
					</div>
				</dl>
			</section>

			<p v-if="isCall" class="text-sm text-ink-gray-5" data-not-stored>
				{{ __("Not stored: the caller's IP address, the query string, the user, and the request and answer bodies.") }}
			</p>
		</div>
	</aside>
</template>

<script setup>
import { Badge, Button } from "frappe-ui";
import { computed } from "vue";

import { __ } from "../../../shared/i18n.js";
import { CALL } from "../lib/duck.js";
import { count, duration, longMoment, splitName } from "../lib/format.js";
import { errorLogId, startedByLabel } from "../lib/runs.js";

const props = defineProps({
	// The run's row of the table (duck.js `runs`).
	run: { type: Object, required: true },
	// Every span of the run (duck.js `run`): the run's own span, then its items.
	spans: { type: Array, default: () => [] },
});
// `error-log` gets the `trace_id` of the run's Error Log (lib/runs.js `errorLogId`).
const emit = defineEmits(["close", "error-log"]);

const isCall = computed(() => props.run.kind === CALL);
// The call's answer: its status, and its size when the framework knew it.
const answer = computed(() => {
	const size = props.run.body_size ? __("{0} bytes", [count(props.run.body_size)]) : "";
	return [props.run.http_status, size].filter(Boolean).join(" · ") || "—";
});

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
</script>
