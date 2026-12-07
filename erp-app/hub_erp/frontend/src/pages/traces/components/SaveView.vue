<!-- License: MIT -->
<!-- Saves what Perspective shows as a view (lib/views.js), under a name. With a saved view open, it saves changes to it, or
saves a new one. -->
<template>
	<Dialog :open="true" :title="__('Save view')" @update:open="(open) => !open && emit('close')">
		<div class="space-y-4" data-save-dialog>
			<FormControl v-model="name" :label="__('Name')" data-view-name />
			<Alert v-if="error" theme="red" :title="error" />
			<Alert v-else-if="taken" theme="amber" :title="__('Replace the view {0}?', [taken.name])" />
		</div>

		<template #actions>
			<div class="flex flex-wrap items-center gap-2">
				<Badge theme="gray" :label="__('Saved in this browser')" />
				<span class="flex-1" />
				<Button :label="__('Cancel')" @click="emit('close')" />
				<template v-if="current">
					<Button :label="__('Save as new')" :disabled="!ready" @click="save(null)" />
					<Button variant="solid" :label="__('Save changes')" :disabled="!ready" @click="save(current.id)" />
				</template>
				<Button v-else variant="solid" :label="taken ? __('Replace') : __('Save')" :disabled="!ready" data-save @click="save(taken?.id ?? null)" />
			</div>
		</template>
	</Dialog>
</template>

<script setup>
import { Alert, Badge, Button, Dialog, FormControl } from "frappe-ui";
import { computed, ref } from "vue";

import { __ } from "../../../shared/i18n.js";

const props = defineProps({
	// The saved view open, if any: the dialog starts on its name.
	current: { type: Object, default: null },
	// Every saved view, to warn of a name that is taken.
	views: { type: Array, default: () => [] },
	// Why the last save failed (the browser would not keep it), if it did.
	error: { type: String, default: "" },
});
// `save` gets `{ id, name }`: `id` null for a new view.
const emit = defineEmits(["save", "close"]);

const name = ref(props.current?.name ?? "");

const ready = computed(() => name.value.trim().length > 0);
const taken = computed(() => props.views.find((view) => view.name === name.value.trim() && view.id !== props.current?.id) ?? null);

function save(id) {
	emit("save", { id, name: name.value.trim() });
}
</script>
