<!-- License: MIT -->
<!-- The Views menu, next to Refresh: the views saved in this browser (lib/views.js). Opening one sets the Operation filter and the
Items card's field; it keeps the date range and the other filters. Each can be renamed or deleted. -->
<template>
	<Popover v-model:open="open" align="end">
		<template #trigger>
			<Button icon-right="lucide-chevron-down" :label="__('Views ({0})', [views.length])" data-views-menu />
		</template>
		<div class="w-80 max-w-[calc(100vw-2rem)] p-2" data-views-list>
			<p class="px-2 pb-1 text-sm text-ink-gray-5">{{ __("Saved in this browser") }}</p>
			<p v-if="!views.length" class="px-2 py-2 text-sm text-ink-gray-6">{{ __("No views yet. Pick an operation and a field in the Items card, then Save view.") }}</p>
			<ul>
				<li v-for="view in views" :key="view.id" class="rounded px-2 py-1.5 hover:bg-surface-gray-1">
					<form v-if="renaming === view.id" class="flex gap-1" @submit.prevent="rename(view)">
						<TextInput v-model="newName" class="flex-1" :aria-label="__('New name')" />
						<Button type="submit" :label="__('Rename')" :disabled="!newName.trim()" />
					</form>
					<div v-else class="flex items-center gap-1">
						<button type="button" class="min-w-0 flex-1 text-left" :data-view="view.name" @click="choose(view)">
							<span class="block truncate text-base text-ink-gray-9">{{ view.name }}</span>
							<span class="block truncate text-sm text-ink-gray-5">{{ splitName(view.operation).short }} · {{ fieldLabel(view.field) }}</span>
						</button>
						<Button variant="ghost" size="sm" :label="__('Rename')" @click="startRename(view)" />
						<Button variant="ghost" size="sm" :label="__('Delete')" @click="remove(view)" />
					</div>
					<div v-if="deleting === view.id" class="mt-1 flex items-center gap-1 text-sm text-ink-gray-7">
						<span class="flex-1">{{ __("Delete the view {0}? It is only in this browser.", [view.name]) }}</span>
						<Button size="sm" theme="red" variant="solid" :label="__('Delete')" @click="confirmRemove(view)" />
					</div>
				</li>
			</ul>
			<Button class="mt-1 w-full" variant="ghost" :label="__('New view from what is on screen…')" :disabled="!canSave" @click="startNew" />
		</div>
	</Popover>
</template>

<script setup>
import { Button, Popover, TextInput } from "frappe-ui";
import { ref } from "vue";

import { __ } from "../../../shared/i18n.js";
import { fieldLabel } from "../lib/breakdown.js";
import { splitName } from "../lib/format.js";

defineProps({
	views: { type: Array, default: () => [] },
	// Whether the Items card shows an operation and a field to save.
	canSave: { type: Boolean, default: false },
});
const emit = defineEmits(["open", "rename", "remove", "new"]);

const open = ref(false);
const renaming = ref(null);
const deleting = ref(null);
const newName = ref("");

function choose(view) {
	open.value = false;
	emit("open", view);
}

function startRename(view) {
	deleting.value = null;
	renaming.value = view.id;
	newName.value = view.name;
}

function rename(view) {
	emit("rename", view, newName.value.trim());
	renaming.value = null;
}

function remove(view) {
	renaming.value = null;
	deleting.value = deleting.value === view.id ? null : view.id;
}

function confirmRemove(view) {
	deleting.value = null;
	emit("remove", view);
}

function startNew() {
	open.value = false;
	emit("new");
}
</script>
