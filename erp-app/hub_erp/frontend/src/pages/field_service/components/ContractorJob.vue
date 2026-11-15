<!-- License: MIT -->
<!-- "One job" for a contractor user (hub_erp/service/contractors/portal.py), in three tabs. Details: the customer's name, phone and address
(left out once the job is finished or cancelled), the unit and the problem. Parts: the claim's parts, each with an Installed tick until
the job is finished. Finish: how the job ended, what was done, the hours on site (when the company asks for them), the other parts
used, the customer's signature or why the customer was not there, and photos. One Finish job button sends the form; the job is then
locked. A contractor has no timer: the hours are one number. Details also has the day of the visit, which the contractor picks and the
office sees (`plan_visit`). A finished job waits for the office's review (Pending Review) and is locked; the office approves it (Completed) or
sends it back with a note, which shows above the tabs, and the Finish form then holds the earlier result to edit again. -->
<template>
	<div class="space-y-3">
		<Button variant="ghost" size="sm" icon-left="lucide-chevron-left" :label="__('Back to jobs')" @click="back" />
		<Skeleton v-if="loading" class="h-40 w-full rounded-lg" />
		<Alert v-else-if="failed" theme="red" :title="__('This job did not load.')" :primary-action="{ label: __('Try again'), onClick: load }" />
		<template v-else>
			<section v-if="job.review_note" class="space-y-1 rounded-lg border border-outline-amber-2 bg-surface-amber-1 p-3" data-review-note>
				<h2 class="text-xs font-semibold uppercase tracking-wide text-ink-amber-8">{{ __("The office sent this back") }}</h2>
				<p class="whitespace-pre-line text-sm text-ink-gray-9">{{ job.review_note }}</p>
			</section>

			<TabButtons v-model="tab" fluid :options="tabs" />

			<template v-if="tab === 'details'">
				<section class="space-y-3 rounded-lg border border-outline-gray-2 bg-surface-base p-3">
					<div class="flex items-start justify-between gap-2">
						<div>
							<h1 class="text-lg font-semibold text-ink-gray-9">{{ job.customer_name || job.subject }}</h1>
							<p v-if="showCompany" class="text-sm text-ink-gray-6" data-company>{{ job.company }}</p>
							<p class="text-sm text-ink-gray-6">{{ timeWindow(job.exp_start_date, job.exp_end_date, { withDay: true }) }}</p>
						</div>
						<Badge :theme="statusTheme" :label="__(job.awaiting_review ? 'Waiting for review' : job.status)" />
					</div>
					<template v-if="!job.details_hidden">
						<div class="grid grid-cols-2 gap-2">
							<Button size="lg" variant="solid" icon-left="lucide-phone" :label="__('Call')" :disabled="!job.tel" @click="host.go(`tel:${job.tel}`)" />
							<Button size="lg" icon-left="lucide-navigation" :label="__('Navigate')" :disabled="!navigation" @click="navigate" />
						</div>
						<p v-if="job.address" class="text-sm text-ink-gray-7">{{ job.address }}</p>
						<p v-if="!job.tel || !job.address" class="text-xs text-ink-gray-5">{{ __("The phone or the address is missing on the customer.") }}</p>
					</template>
					<p v-else class="text-xs text-ink-gray-5" data-hidden>
						{{ __("The customer's name, phone and address are not shown once a job is finished or cancelled.") }}
					</p>
				</section>

				<section v-if="job.can_finish" class="space-y-2 rounded-lg border border-outline-gray-2 bg-surface-base p-3" data-plan>
					<h2 class="text-xs font-semibold uppercase tracking-wide text-ink-gray-5">{{ __("Visit day") }}</h2>
					<TextInput v-model="day" type="date" :label="__('Day of the visit')" data-day />
					<Button :label="__('Save day')" :loading="busy === 'plan'" :disabled="!day || Boolean(busy)" @click="plan" />
					<Alert v-if="planError" theme="red" :title="planError" />
					<p v-else-if="dayShown" class="text-xs text-ink-gray-5" data-day-saved>{{ __("The office sees this day.") }}</p>
				</section>

				<section v-if="job.serial_no || job.item_code" class="space-y-2 rounded-lg border border-outline-gray-2 bg-surface-base p-3">
					<h2 class="text-xs font-semibold uppercase tracking-wide text-ink-gray-5">{{ __("Unit") }}</h2>
					<p class="text-base font-medium text-ink-gray-9">{{ job.item_name || job.item_code }}</p>
					<p v-if="job.serial_no" class="text-sm text-ink-gray-6">{{ job.serial_no }}</p>
				</section>

				<section v-if="job.problem" class="space-y-1 rounded-lg border border-outline-gray-2 bg-surface-base p-3">
					<h2 class="text-xs font-semibold uppercase tracking-wide text-ink-gray-5">{{ __("Problem") }}</h2>
					<p class="whitespace-pre-line text-sm text-ink-gray-8">{{ job.problem }}</p>
				</section>
			</template>

			<template v-else-if="tab === 'parts'">
				<section v-if="job.parts.length" class="space-y-2 rounded-lg border border-outline-gray-2 bg-surface-base p-3">
					<h2 class="text-xs font-semibold uppercase tracking-wide text-ink-gray-5">{{ __("Parts") }}</h2>
					<ul class="divide-y divide-outline-gray-1">
						<li v-for="part in job.parts" :key="part.name" class="flex items-center justify-between gap-2 py-2" data-part>
							<div>
								<p class="text-sm font-medium text-ink-gray-9">{{ part.item_name || part.item_code }}</p>
								<p class="text-xs text-ink-gray-5">{{ part.item_code }} · {{ __("Qty") }} {{ part.qty }}</p>
							</div>
							<div class="flex items-center gap-2">
								<Badge :theme="part.action === 'Add' ? 'blue' : 'gray'" :label="part.action === 'Add' ? __('Add') : __('Remove')" />
								<Checkbox
									v-if="job.can_finish"
									:model-value="installed.has(part.name)"
									:label="__('Installed')"
									@update:model-value="tick(part.name, $event)"
								/>
								<Badge v-else-if="part.installed" theme="green" :label="__('Installed')" />
							</div>
						</li>
					</ul>
					<p v-if="!job.can_finish && job.other_parts_used" class="whitespace-pre-line text-sm text-ink-gray-8" data-other-parts>
						{{ __("Other parts used") }}: {{ job.other_parts_used }}
					</p>
				</section>
				<p v-else class="rounded-lg border border-outline-gray-2 p-4 text-center text-sm text-ink-gray-6" data-no-parts>{{ __("No parts on this job.") }}</p>
			</template>

			<template v-else>
				<section v-if="job.is_done" class="space-y-2 rounded-lg border border-outline-gray-2 bg-surface-base p-3" data-result>
					<h2 class="text-xs font-semibold uppercase tracking-wide text-ink-gray-5">{{ __("Result") }}</h2>
					<p v-if="job.awaiting_review" class="text-sm font-medium text-ink-gray-8" data-awaiting-review>
						{{ __("Your result is waiting for the office to review it.") }}
					</p>
					<p v-else-if="job.status === 'Completed'" class="text-sm font-medium text-ink-gray-8" data-approved>
						{{ __("The office approved this result.") }}
					</p>
					<Badge :theme="statusTheme" :label="__(job.completion_status || job.status)" />
					<p v-if="job.work_done" class="whitespace-pre-line text-sm text-ink-gray-8">{{ job.work_done }}</p>
					<p v-if="job.hours" class="text-sm text-ink-gray-6">{{ __("Hours on site") }}: {{ hoursLabel(job.hours) }}</p>
					<p v-if="job.customer_not_present" class="text-sm text-ink-gray-6">{{ __("The customer was not there") }}: {{ job.not_present_reason }}</p>
					<p v-else-if="job.signed" class="text-sm text-ink-gray-6">{{ __("Signed by") }} {{ job.signed_by }}</p>
					<ul v-if="job.photos.length" class="text-sm text-ink-gray-7">
						<li v-for="photo in job.photos" :key="photo.name">{{ photo.file_name }}</li>
					</ul>
				</section>

				<section v-else class="space-y-3 rounded-lg border border-outline-gray-2 bg-surface-base p-3" data-finish>
					<h2 class="text-xs font-semibold uppercase tracking-wide text-ink-gray-5">{{ __("Finish") }}</h2>
					<div>
						<p class="mb-1 text-sm font-medium text-ink-gray-8">{{ __("How did the job end?") }}</p>
						<TabButtons v-model="form.completionStatus" fluid :options="statusOptions" />
					</div>
					<Textarea v-model="form.workDone" :label="__('Work done')" :rows="3" :placeholder="__('What did you do?')" />
					<TextInput
						v-if="job.show_hours"
						v-model="form.hours"
						type="number"
						inputmode="decimal"
						step="0.25"
						min="0.25"
						max="24"
						:label="__('Hours on site')"
						data-hours
					/>
					<Textarea v-model="form.otherPartsUsed" :label="__('Other parts used')" :rows="2" :placeholder="__('Parts that are not on the Parts tab')" />

					<div class="space-y-2" data-signature>
						<Checkbox v-model="form.customerNotPresent" :label="__('Customer not present')" />
						<Textarea v-if="form.customerNotPresent" v-model="form.notPresentReason" :label="__('Why was the customer not there?')" :rows="2" />
						<template v-else>
							<TextInput v-model="form.signedBy" :label="__('Signed by')" :placeholder="__('Customer name')" />
							<SignaturePad v-model="form.signature" />
						</template>
					</div>

					<div class="space-y-2" data-photos>
						<h3 class="text-sm font-medium text-ink-gray-8">{{ __("Photos") }} ({{ photos.length }} / {{ job.max_photos }})</h3>
						<ul v-if="photos.length" class="divide-y divide-outline-gray-1">
							<li v-for="photo in photos" :key="photo.name" class="flex items-center justify-between gap-2 py-1" data-photo>
								<span class="truncate text-sm text-ink-gray-8">{{ photo.file_name }}</span>
								<Button v-if="photo.own" variant="ghost" size="sm" :label="__('Delete')" :disabled="busy === 'photo'" @click="removePhoto(photo)" />
							</li>
						</ul>
						<input ref="picker" type="file" class="hidden" :accept="PHOTO_TYPES" data-picker @change="addPhoto" />
						<Button
							icon-left="lucide-camera"
							:label="__('Add photo')"
							:loading="busy === 'photo'"
							:disabled="photos.length >= job.max_photos"
							@click="picker.click()"
						/>
						<Alert v-if="photoError" theme="red" :title="photoError" />
					</div>

					<p v-if="problem" class="text-xs text-ink-gray-5" data-problem>{{ problem }}</p>
					<Alert v-if="error" theme="red" :title="error" />
					<Button class="w-full" size="lg" variant="solid" :label="__('Finish job')" :loading="busy === 'finish'" :disabled="Boolean(problem) || Boolean(busy)" @click="finish" />
				</section>
			</template>
		</template>
	</div>
</template>

<script setup>
import { Alert, Badge, Button, Checkbox, Skeleton, TabButtons, Textarea, TextInput } from "frappe-ui";
import { computed, onMounted, reactive, ref, watch } from "vue";
import { useRouter } from "vue-router";

import { useHost } from "../../../shared/host.js";
import { __ } from "../../../shared/i18n.js";
import { useReloads } from "../lib/context.js";
import { PHOTO_TYPES, finishArguments, finishProblem } from "../lib/finish.js";
import { navigateLink, platformOf } from "../lib/navigate.js";
import { hoursLabel, timeWindow } from "../lib/visit.js";
import SignaturePad from "./SignaturePad.vue";

const props = defineProps({ task: { type: String, required: true } });
const host = useHost();
const router = useRouter();
const reloads = useReloads();

const tab = ref("details");
const job = ref(null);
// Navigate opens the phone's own map app (lib/navigate.js).
const navigation = computed(() => job.value && navigateLink(platformOf(host.userAgent), job.value));
const navigate = () => host.go(navigation.value.url, { newTab: navigation.value.newTab });
const loading = ref(true);
const failed = ref(false);
const busy = ref("");
const error = ref("");
const photoError = ref("");
const planError = ref("");
const day = ref("");
const dayShown = ref(false);
const photos = ref([]);
const installed = ref(new Set());
const picker = ref(null);
const form = reactive({
	completionStatus: "",
	workDone: "",
	hours: "",
	otherPartsUsed: "",
	customerNotPresent: false,
	notPresentReason: "",
	signedBy: "",
	signature: "",
});

const tabs = computed(() => [
	{ value: "details", label: __("Details") },
	{ value: "parts", label: __("Parts") },
	{ value: "finish", label: job.value?.is_done ? __("Result") : __("Finish") },
]);
const statusOptions = [
	{ value: "Fully Completed", label: __("Done") },
	{ value: "Partially Completed", label: __("Needs another visit") },
];
const showCompany = computed(() => (host.boot?.companies?.length ?? 0) > 1);
const statusTheme = computed(() => {
	if (job.value.status === "Cancelled") return "red";
	if (job.value.awaiting_review) return "blue";
	if (job.value.status !== "Completed") return "gray";
	return job.value.completion_status === "Partially Completed" ? "amber" : "green";
});
const problem = computed(() => finishProblem(job.value, form));

// Back to the list the person came from, with its tab, search and company; a job opened from a link goes to the list.
function back() {
	if (window.history.state?.back) router.back();
	else router.push({ name: "jobs" });
}

async function load() {
	loading.value = true;
	failed.value = false;
	try {
		const firstLoad = !job.value;
		job.value = await host.call("get_visit", { task: props.task });
		photos.value = job.value.photos;
		if (firstLoad) {
			installed.value = new Set(job.value.parts.filter((part) => part.installed).map((part) => part.name));
			form.otherPartsUsed = job.value.other_parts_used || "";
			form.hours = job.value.hours ? String(job.value.hours) : "";
			// A job the office sent back opens with the result it had; the customer's signature stays on the job.
			form.completionStatus = job.value.completion_status || "";
			form.workDone = job.value.work_done || "";
			form.customerNotPresent = Boolean(job.value.customer_not_present);
			form.notPresentReason = job.value.not_present_reason || "";
			form.signedBy = job.value.signed_by || "";
			day.value = String(job.value.exp_start_date || "").slice(0, 10);
		}
	} catch {
		failed.value = true;
	} finally {
		loading.value = false;
	}
}

function tick(name, on) {
	const next = new Set(installed.value);
	if (on) next.add(name);
	else next.delete(name);
	installed.value = next;
}

async function addPhoto(event) {
	const file = event.target.files?.[0];
	event.target.value = "";
	if (!file) return;
	busy.value = "photo";
	photoError.value = "";
	try {
		photos.value = (await host.upload("upload_photo", file, { task: props.task })).photos;
	} catch (failure) {
		photoError.value = failure.message || __("The photo was not added. Try again.");
	} finally {
		busy.value = "";
	}
}

async function removePhoto(photo) {
	busy.value = "photo";
	photoError.value = "";
	try {
		photos.value = (await host.call("delete_photo", { task: props.task, file: photo.name })).photos;
	} catch {
		photoError.value = __("The photo was not deleted. Try again.");
	} finally {
		busy.value = "";
	}
}

// The contractor picks the day of the visit; the office reads it on the Task. The server refuses a day that has passed.
async function plan() {
	busy.value = "plan";
	planError.value = "";
	dayShown.value = false;
	try {
		job.value = await host.call("plan_visit", { task: props.task, day: day.value });
		dayShown.value = true;
	} catch {
		planError.value = __("The day was not saved. Pick today or a later day, and check the connection.");
	} finally {
		busy.value = "";
	}
}

async function finish() {
	busy.value = "finish";
	error.value = "";
	try {
		job.value = await host.call("finish_visit", finishArguments(job.value, form, installed.value));
		photos.value = job.value.photos;
	} catch {
		error.value = __("The job was not finished. Check the form and the connection and try again.");
	} finally {
		busy.value = "";
	}
}

watch(reloads, load);

onMounted(load);
</script>
