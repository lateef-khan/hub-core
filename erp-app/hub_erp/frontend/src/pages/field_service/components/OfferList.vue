<!-- License: MIT -->
<!-- The Offers tab of a contractor user: the open offers of the person's companies (`offer_portal.my_offers`), the soonest reply first.
Each shows the job as the offer email does before an Accept (no customer name, phone or address), the pay estimate and the time to answer.
Accept asks once more, with the day to visit by and the pay estimate, since it is a promise (`offers.acceptQuestion`); then the job opens,
where the contractor picks the day. Decline offers a reason and a note, both optional. A refused answer (the offer was answered, closed or
ran out in the meantime) says so and reads the list again. -->
<template>
	<div class="space-y-2">
		<div v-if="loading" class="space-y-2" aria-busy="true">
			<Skeleton v-for="n in 3" :key="n" class="h-28 w-full rounded-lg" />
		</div>
		<Alert v-else-if="failed" theme="red" :title="__('The offers did not load.')" :primary-action="{ label: __('Try again'), onClick: reload }" />
		<p v-else-if="!offers.length" class="rounded-lg border border-outline-gray-2 p-4 text-center text-sm text-ink-gray-6" data-empty>
			{{ __("No offers.") }}
		</p>
		<ul v-else class="space-y-2" data-tab="offers">
			<li v-for="offer in offers" :key="offer.name" class="space-y-2 rounded-lg border border-outline-gray-2 bg-surface-base p-3" data-offer>
				<div class="flex items-start justify-between gap-2">
					<span class="text-base font-semibold text-ink-gray-9">{{ offer.subject }}</span>
					<Badge theme="blue" :label="__('Answer by {0}', [replyLabel(offer.reply_by)])" data-reply-by />
				</div>
				<p v-if="showCompany" class="text-sm text-ink-gray-6" data-company>{{ offer.company }}</p>
				<p v-if="offer.item_name" class="text-sm text-ink-gray-6">{{ offer.item_name }}<template v-if="offer.postal_code"> · {{ offer.postal_code }}</template></p>
				<p v-if="timeWindow(offer.exp_start_date, offer.exp_end_date, { withDay: true })" class="text-sm text-ink-gray-6" data-planned>
					{{ timeWindow(offer.exp_start_date, offer.exp_end_date, { withDay: true }) }}
				</p>
				<p v-if="offer.problem" class="whitespace-pre-line text-sm text-ink-gray-8">{{ offer.problem }}</p>
				<p v-if="payLine(offer)" class="text-sm font-medium text-ink-gray-9" data-pay>{{ payLine(offer) }}</p>

				<div v-if="asking?.offer === offer.name && asking.mode === 'accept'" class="space-y-2 rounded-md bg-surface-gray-1 p-3" data-confirm>
					<p class="text-sm font-medium text-ink-gray-9">{{ acceptQuestion(offer) }}</p>
					<p v-if="payLine(offer)" class="text-sm text-ink-gray-7">{{ payLine(offer) }}</p>
					<div class="grid grid-cols-2 gap-2">
						<Button variant="solid" :label="__('Yes, accept the job')" :loading="busy" :disabled="busy" data-confirm-accept @click="accept(offer)" />
						<Button :label="__('Cancel')" :disabled="busy" @click="asking = null" />
					</div>
				</div>

				<div v-else-if="asking?.offer === offer.name && asking.mode === 'decline'" class="space-y-2 rounded-md bg-surface-gray-1 p-3" data-decline>
					<select
						v-model="reason"
						class="w-full rounded border border-outline-gray-2 bg-surface-base px-2 py-1.5 text-sm text-ink-gray-8"
						:aria-label="__('Why not? (optional)')"
						data-reason
					>
						<option value="">{{ __("Why not? (optional)") }}</option>
						<option v-for="item in reasons" :key="item.value" :value="item.value">{{ item.label }}</option>
					</select>
					<Textarea
						v-model="note"
						:rows="2"
						:placeholder="__('A note for the office (optional)')"
						:aria-label="__('A note for the office (optional)')"
						data-note
					/>
					<div class="grid grid-cols-2 gap-2">
						<Button theme="red" variant="solid" :label="__('Decline the job')" :loading="busy" :disabled="busy" data-confirm-decline @click="decline(offer)" />
						<Button :label="__('Cancel')" :disabled="busy" @click="asking = null" />
					</div>
				</div>

				<div v-else class="grid grid-cols-2 gap-2">
					<Button size="lg" variant="solid" :label="__('Accept')" data-accept @click="ask(offer, 'accept')" />
					<Button size="lg" :label="__('Decline')" data-decline-button @click="ask(offer, 'decline')" />
				</div>
			</li>
		</ul>
		<!-- A description, not a title: the title stays on one line and cuts the sentence on a phone; a description wraps. -->
		<Alert v-if="refused" theme="red" :description="refused" data-refused />
	</div>
</template>

<script setup>
import { Alert, Badge, Button, Skeleton, Textarea } from "frappe-ui";
import { computed, onMounted, ref, watch } from "vue";
import { useRouter } from "vue-router";

import { useHost } from "../../../shared/host.js";
import { __ } from "../../../shared/i18n.js";
import { useReloads } from "../lib/context.js";
import { OFFER_API, acceptArguments, acceptQuestion, declineArguments, declineReasons, payLine } from "../lib/offers.js";
import { serverReason } from "../lib/page_options.js";
import { dayLabel, parseServerDateTime, timeWindow } from "../lib/visit.js";

const props = defineProps({ company: { type: String, default: "" } });
const host = useHost();
const router = useRouter();
const reloads = useReloads();

const offers = ref([]);
const loading = ref(true);
const failed = ref(false);
const busy = ref(false);
const refused = ref("");
// The offer being answered and how: nothing is sent until the person confirms.
const asking = ref(null);
const reason = ref("");
const note = ref("");
const reasons = declineReasons();

const showCompany = computed(() => (host.boot?.companies?.length ?? 0) > 1);

// "Nov 5, 9:00 AM": the day and the hour the offer closes.
function replyLabel(text) {
	const when = parseServerDateTime(text);
	return when ? `${dayLabel(text)}, ${when.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" })}` : "";
}

async function reload() {
	loading.value = true;
	failed.value = false;
	try {
		offers.value = await host.request(`${OFFER_API}.my_offers`, { company: props.company || undefined });
	} catch {
		failed.value = true;
	} finally {
		loading.value = false;
	}
}

function ask(offer, mode) {
	asking.value = { offer: offer.name, mode };
	reason.value = "";
	note.value = "";
	refused.value = "";
}

// A call the server refused (the offer was answered, closed or ran out, or the connection failed) reads the list again, since the
// offer is probably gone. The screen says the server's own sentence in place, or the general one when the server gave none, so the
// call is `silent`: the framework's own dialog would say the same sentence a second time.
async function answer(args, done) {
	busy.value = true;
	refused.value = "";
	try {
		await host.request(`${OFFER_API}.answer_offer`, args, { silent: true });
		asking.value = null;
		await done();
	} catch (error) {
		asking.value = null;
		refused.value = serverReason(error) || __("The answer was not accepted. The offer may have closed, or the connection failed. The list is read again.");
		await reload();
	} finally {
		busy.value = false;
	}
}

const accept = (offer) => answer(acceptArguments(offer), () => router.push({ name: "job", params: { job: offer.task } }));
const decline = (offer) => answer(declineArguments(offer, reason.value, note.value), reload);

watch(() => props.company, reload);
watch(reloads, reload);

onMounted(reload);
</script>
