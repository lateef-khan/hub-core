<!-- License: MIT -->
<!-- One box for a name, phone, email, serial no or order number. The answers are customers; a pick goes to that customer. -->
<template>
	<div class="relative max-w-xl">
		<TextInput
			v-model="text"
			type="search"
			size="md"
			autocomplete="off"
			:placeholder="__('Search a name, phone, email, serial no or order')"
			:aria-label="__('Search a customer')"
			@update:model-value="ask"
			@keydown.esc="close"
		/>
		<ul
			v-if="open"
			role="listbox"
			class="absolute inset-x-0 top-full z-10 mt-1 max-h-96 overflow-auto rounded-lg border border-outline-gray-2 bg-surface-white p-1 shadow-xl"
		>
			<li v-if="searching" class="px-2 py-1.5 text-sm text-ink-gray-5">{{ __("Searching...") }}</li>
			<li v-else-if="!results.length" class="px-2 py-1.5 text-sm text-ink-gray-5">{{ __("No customer found") }}</li>
			<li v-for="row in results" :key="`${row.customer}-${row.kind}-${row.match}`" role="option">
				<button type="button" class="block w-full rounded px-2 py-1.5 text-start hover:bg-surface-gray-2" @click="choose(row.customer)">
					<span class="block text-sm text-ink-gray-9">{{ row.customer_name }}</span>
					<span v-if="row.match" class="block text-xs text-ink-gray-5">{{ __(row.kind) }} · {{ row.match }}</span>
				</button>
			</li>
		</ul>
	</div>
</template>

<script setup>
import { TextInput } from "frappe-ui";
import { onBeforeUnmount, ref } from "vue";

import { useHost } from "../../../shared/host.js";
import { __ } from "../../../shared/i18n.js";
import { createSearch, MIN_LENGTH } from "../lib/search.js";

const host = useHost();
const text = ref("");
const open = ref(false);
const searching = ref(false);
const results = ref([]);
const search = createSearch((query) => host.call("find", { query }));
let asked = "";

// TextInput emits the same text again on blur (its `change`), and a press on a row blurs the box: a new search there would
// swap the rows between mouse down and mouse up, and the click would be lost.
function ask(value) {
	if (value === asked) return;
	asked = value;
	open.value = String(value || "").trim().length >= MIN_LENGTH;
	searching.value = open.value;
	search.ask(value, (rows) => {
		results.value = rows;
		searching.value = false;
	});
}

function close() {
	search.cancel();
	open.value = false;
}

function choose(customer) {
	close();
	text.value = asked = "";
	host.open(customer);
}

onBeforeUnmount(() => search.cancel());
</script>
