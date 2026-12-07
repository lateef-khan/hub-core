<!-- License: MIT -->
<!-- The Views menu, next to Refresh: the starter views (lib/starter_views.js), then the views saved in this browser
(lib/views.js). Opening one shows it in Perspective, over the date range loaded. A saved view can be renamed or deleted. -->
<template>
	<Popover v-model:open="open" align="end">
		<template #trigger>
			<Button icon-right="lucide-chevron-down" :label="__('Views')" data-views-menu />
		</template>
		<div class="max-h-[70vh] w-80 max-w-[calc(100vw-2rem)] overflow-y-auto p-2" data-views-list>
			<p class="px-2 pb-1 text-sm text-ink-gray-5">{{ __("To start with") }}</p>
			<ul>
				<li v-for="view in starters" :key="view.id">
					<button
						type="button"
						class="w-full truncate rounded px-2 py-1.5 text-left text-base text-ink-gray-9 hover:bg-surface-gray-1"
						:data-view="view.name"
						@click="choose(view)"
					>
						{{ view.name }}
					</button>
				</li>
			</ul>

			<p class="mt-2 border-t border-outline-gray-1 px-2 pb-1 pt-2 text-sm text-ink-gray-5">{{ __("Saved in this browser") }}</p>
			<p v-if="!views.length" class="px-2 py-2 text-sm text-ink-gray-6">{{ __("No views yet. Set up what you want to see, then save it as a view.") }}</p>
			<ul>
				<li v-for="view in views" :key="view.id" class="rounded px-2 py-1.5 hover:bg-surface-gray-1">
					<form v-if="renaming === view.id" class="flex gap-1" @submit.prevent="rename(view)">
						<TextInput v-model="newName" class="flex-1" :aria-label="__('New name')" />
						<Button type="submit" :label="__('Rename')" :disabled="!newName.trim()" />
					</form>
					<div v-else class="flex items-center gap-1">
						<button type="button" class="min-w-0 flex-1 truncate text-left text-base text-ink-gray-9" :data-view="view.name" @click="choose(view)">
							{{ view.name }}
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
			<Button class="mt-1 w-full" variant="ghost" :label="__('Save what is on screen as a view…')" :disabled="!canSave" data-save-view @click="startNew" />
		</div>
	</Popover>
</template>

<script setup>
import { Button, Popover, TextInput } from "frappe-ui";
import { ref } from "vue";

import { __ } from "../../../shared/i18n.js";

defineProps({
	// The starter views: `{ id, name, config }`.
	starters: { type: Array, default: () => [] },
	// The saved views: `{ id, name, config, updated }`.
	views: { type: Array, default: () => [] },
	// Whether Perspective shows something to save.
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
