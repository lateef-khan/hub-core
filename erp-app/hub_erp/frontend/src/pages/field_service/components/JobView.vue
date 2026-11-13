<!-- License: MIT -->
<!-- "One job" (ERPNext's visit, the Task), in three tabs. Details: who and where (Call, Navigate), the unit and its coverage, the problem.
Parts: the claim's parts, read-only. Finish: the timer, and what the technician writes when the work is done: how it ended, Work Done,
the signature. One Complete job button writes the same Task fields the Desk form does (hub_erp/service/phone_visit.py), so the claim and
its Issue close by the Task's own hooks. -->
<template>
	<div class="space-y-3">
		<Button variant="ghost" size="sm" icon-left="lucide-chevron-left" :label="__('Back to jobs')" @click="back" />
		<Skeleton v-if="loading" class="h-40 w-full rounded-lg" />
		<Alert v-else-if="failed" theme="red" :title="__('This job did not load.')" :primary-action="{ label: __('Try again'), onClick: load }" />
		<template v-else>
			<TabButtons v-model="tab" fluid :options="tabs" />

			<template v-if="tab === 'details'">
				<section class="space-y-3 rounded-lg border border-outline-gray-2 bg-surface-base p-3">
					<div class="flex items-start justify-between gap-2">
						<div>
							<h1 class="text-lg font-semibold text-ink-gray-9">{{ visit.customer_name || visit.subject }}</h1>
							<p class="text-sm text-ink-gray-6">{{ timeWindow(visit.exp_start_date, visit.exp_end_date, { withDay: true }) }}</p>
						</div>
						<Badge :theme="statusTheme" :label="__(visit.status)" />
					</div>
					<template v-if="!visit.details_hidden">
						<div class="grid grid-cols-2 gap-2">
							<Button size="lg" variant="solid" icon-left="lucide-phone" :label="__('Call')" :disabled="!visit.tel" @click="host.go(`tel:${visit.tel}`)" />
							<Button size="lg" icon-left="lucide-navigation" :label="__('Navigate')" :disabled="!navigation" @click="navigate" />
						</div>
						<p v-if="visit.address" class="text-sm text-ink-gray-7">{{ visit.address }}</p>
						<p v-if="!visit.tel || !visit.address" class="text-xs text-ink-gray-5">
							{{ __("The phone or the address is missing on the customer.") }}
						</p>
					</template>
					<p v-else class="text-xs text-ink-gray-5" data-taken-away>{{ __("This job was taken away from you.") }}</p>
				</section>

				<section v-if="visit.serial_no" class="space-y-2 rounded-lg border border-outline-gray-2 bg-surface-base p-3">
					<h2 class="text-xs font-semibold uppercase tracking-wide text-ink-gray-5">{{ __("Unit") }}</h2>
					<p class="text-base font-medium text-ink-gray-9">{{ visit.item_name || visit.item_code }}</p>
					<p class="text-sm text-ink-gray-6">{{ visit.serial_no }}</p>
					<CoverageChips :visit="visit" />
				</section>

				<section v-if="visit.problem" class="space-y-1 rounded-lg border border-outline-gray-2 bg-surface-base p-3">
					<h2 class="text-xs font-semibold uppercase tracking-wide text-ink-gray-5">{{ __("Problem") }}</h2>
					<p class="whitespace-pre-line text-sm text-ink-gray-8">{{ visit.problem }}</p>
				</section>
			</template>

			<template v-else-if="tab === 'parts'">
				<section v-if="visit.parts.length" class="space-y-2 rounded-lg border border-outline-gray-2 bg-surface-base p-3">
					<h2 class="text-xs font-semibold uppercase tracking-wide text-ink-gray-5">{{ __("Parts") }}</h2>
					<ul class="divide-y divide-outline-gray-1">
						<li v-for="(part, index) in visit.parts" :key="index" class="flex items-center justify-between gap-2 py-2" data-part>
							<div>
								<p class="text-sm font-medium text-ink-gray-9">{{ part.item_name || part.item_code }}</p>
								<p class="text-xs text-ink-gray-5">{{ part.item_code }} · {{ __("Qty") }} {{ part.qty }}</p>
							</div>
							<div class="flex gap-1">
								<Badge :theme="part.action === 'Add' ? 'blue' : 'gray'" :label="part.action === 'Add' ? __('Add') : __('Remove')" />
								<Badge :theme="part.covered ? 'green' : 'gray'" :label="part.covered ? __('Covered') : __('Billed')" />
							</div>
						</li>
					</ul>
				</section>
				<p v-else class="rounded-lg border border-outline-gray-2 p-4 text-center text-sm text-ink-gray-6" data-no-parts>{{ __("No parts on this job.") }}</p>
			</template>

			<template v-else>
				<section class="space-y-2 rounded-lg border border-outline-gray-2 bg-surface-base p-3">
					<h2 class="text-xs font-semibold uppercase tracking-wide text-ink-gray-5">{{ __("Time") }}</h2>
					<div class="flex items-center justify-between gap-2">
						<span class="font-mono text-2xl font-semibold text-ink-gray-9" data-timer>{{ clock(elapsed) }}</span>
						<Button
							v-if="!visit.is_done"
							size="lg"
							:variant="running ? 'subtle' : 'solid'"
							:theme="running ? 'red' : 'gray'"
							:icon-left="running ? 'lucide-square' : 'lucide-play'"
							:label="running ? __('Stop timer') : __('Start timer')"
							:loading="busy === 'timer'"
							:disabled="!visit.can_write"
							@click="running ? stopTimer() : startTimer()"
						/>
						<Button v-else-if="running" size="lg" icon-left="lucide-x" :label="__('Discard timer')" @click="discardTimer" />
					</div>
					<Alert
						v-if="timerError"
						theme="red"
						:description="timerError"
						:primary-action="running ? { label: __('Discard timer'), onClick: discardTimer } : undefined"
					/>
					<p class="text-xs text-ink-gray-5">{{ __("Logged on this job") }}: {{ hoursLabel(visit.hours_logged) }}</p>
				</section>

				<section v-if="visit.is_done" class="space-y-2 rounded-lg border border-outline-gray-2 bg-surface-base p-3" data-result>
					<h2 class="text-xs font-semibold uppercase tracking-wide text-ink-gray-5">{{ __("Result") }}</h2>
					<Badge :theme="visit.completion_status === 'Fully Completed' ? 'green' : 'amber'" :label="__(visit.completion_status || visit.status)" />
					<p v-if="visit.work_done" class="whitespace-pre-line text-sm text-ink-gray-8">{{ visit.work_done }}</p>
					<p v-if="visit.signed" class="text-sm text-ink-gray-6">{{ __("Signed by") }} {{ visit.signed_by || __("the customer") }}</p>
				</section>

				<section v-else class="space-y-3 rounded-lg border border-outline-gray-2 bg-surface-base p-3" data-finish>
					<h2 class="text-xs font-semibold uppercase tracking-wide text-ink-gray-5">{{ __("Finish") }}</h2>
					<div>
						<p class="mb-1 text-sm font-medium text-ink-gray-8">{{ __("How did the job end?") }}</p>
						<TabButtons v-model="completionStatus" fluid :options="statusOptions" />
						<p class="mt-1 text-xs text-ink-gray-5">{{ statusHint }}</p>
					</div>
					<Textarea v-model="workDone" :label="__('Work done')" :rows="3" :placeholder="__('What did you do?')" />
					<TextInput v-model="signedBy" :label="__('Signed by')" :placeholder="__('Customer name')" />
					<SignaturePad v-model="signature" />
					<Alert v-if="error" theme="red" :title="error" />
					<Button
						class="w-full"
						size="lg"
						variant="solid"
						:label="__('Complete job')"
						:loading="busy === 'complete'"
						:disabled="!canComplete"
						@click="complete"
					/>
				</section>
			</template>
		</template>
	</div>
</template>

<script setup>
import { Alert, Badge, Button, Skeleton, TabButtons, Textarea, TextInput } from "frappe-ui";
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { useRouter } from "vue-router";

import { useHost } from "../../../shared/host.js";
import { __ } from "../../../shared/i18n.js";
import { useReloads } from "../lib/context.js";
import { navigateLink, platformOf } from "../lib/navigate.js";
import { createTimer, timerKey } from "../lib/timer.js";
import { clock, completionArguments, hoursLabel, timeWindow } from "../lib/visit.js";
import CoverageChips from "./CoverageChips.vue";
import SignaturePad from "./SignaturePad.vue";

const props = defineProps({ task: { type: String, required: true } });
const host = useHost();
const router = useRouter();
const reloads = useReloads();
const timer = createTimer(host.storage, timerKey(host.user, props.task), host.now);

const tab = ref("details");
const tabs = computed(() => [
	{ value: "details", label: __("Details") },
	{ value: "parts", label: __("Parts") },
	{ value: "finish", label: visit.value?.is_done ? __("Result") : __("Finish") },
]);
const visit = ref(null);
// Navigate opens the phone's own map app (lib/navigate.js).
const navigation = computed(() => visit.value && navigateLink(platformOf(host.userAgent), visit.value));
const navigate = () => host.go(navigation.value.url, { newTab: navigation.value.newTab });
const loading = ref(true);
const failed = ref(false);
const busy = ref("");
const error = ref("");
const timerError = ref("");
const completionStatus = ref("");
const workDone = ref("");
const signedBy = ref("");
const signature = ref("");
const running = ref(false);
const elapsed = ref(0);
let ticker = null;

const statusOptions = [
	{ value: "Fully Completed", label: __("Done") },
	{ value: "Partially Completed", label: __("Needs another visit") },
];
const hints = {
	"Fully Completed": __("The warranty claim and its case are closed."),
	"Partially Completed": __("The warranty claim stays open for the next visit."),
};
const statusHint = computed(() => hints[completionStatus.value] || __("Choose how it ended to complete the job."));
const statusTheme = computed(() => ({ Working: "blue", Completed: "green", Cancelled: "red" })[visit.value.status] || "gray");
const canComplete = computed(() => Boolean(completionStatus.value) && !busy.value && visit.value?.can_write);

// Back to the list the person came from, with its tab and search; a job opened from a link goes to the list.
function back() {
	if (window.history.state?.back) router.back();
	else router.push({ name: "jobs" });
}

function tick() {
	running.value = Boolean(timer.running());
	elapsed.value = timer.elapsed();
}

async function load() {
	loading.value = true;
	failed.value = false;
	try {
		const firstLoad = !visit.value;
		visit.value = await host.call("get_visit", { task: props.task });
		if (firstLoad) {
			completionStatus.value = visit.value.completion_status || "";
			workDone.value = visit.value.work_done || "";
			signedBy.value = visit.value.signed_by || "";
		}
	} catch {
		failed.value = true;
	} finally {
		loading.value = false;
	}
}

// The timer starts the visit: an Open visit becomes Working, and its claim Work In Progress.
async function startTimer() {
	busy.value = "timer";
	timerError.value = "";
	try {
		const started = await host.call("start_visit", { task: props.task });
		timer.start(started.started_at);
		visit.value.status = started.status;
		tick();
	} catch {
		timerError.value = __("The timer did not start. Try again.");
	} finally {
		busy.value = "";
	}
}

async function stopTimer() {
	busy.value = "timer";
	timerError.value = "";
	try {
		const logged = await host.call("log_time", { task: props.task, started_at: timer.running().startedAt });
		timer.clear();
		visit.value.hours_logged = logged.hours_logged;
		tick();
		return true;
	} catch {
		timerError.value = __("The time was not written. Try again, or discard the timer and ask the office to add the time.");
		return false;
	} finally {
		busy.value = "";
	}
}

function discardTimer() {
	timer.clear();
	timerError.value = "";
	tick();
}

// A running timer is written to the Timesheet first, so the job's time is never lost to the button.
async function complete() {
	error.value = "";
	try {
		if (timer.running() && !(await stopTimer())) {
			error.value = __("The job was not completed. The timer's time was not written.");
			return;
		}
		busy.value = "complete";
		visit.value = await host.call(
			"complete_visit",
			completionArguments(visit.value, {
				completionStatus: completionStatus.value,
				workDone: workDone.value,
				signedBy: signedBy.value,
				signature: signature.value,
			}),
		);
	} catch {
		error.value = __("The job was not completed. Check the connection and try again.");
	} finally {
		busy.value = "";
	}
}

watch(reloads, load);

onMounted(async () => {
	await load();
	tick();
	ticker = setInterval(tick, 1000);
});
onBeforeUnmount(() => clearInterval(ticker));
</script>
