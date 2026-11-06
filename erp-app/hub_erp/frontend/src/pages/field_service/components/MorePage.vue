<!-- License: MIT -->
<!-- More, the last place of a contractor user's phone bar: what the brand button at the top of the page holds on a computer (lib/user_menu.js).
The company and the person, then each row of the user menu: Log out, and for a desk user Apps and Theme with their choices. -->
<template>
	<div class="space-y-4">
		<div class="flex items-center gap-2" data-who>
			<img v-if="boot.brand_logo" :src="boot.brand_logo" :alt="boot.brand_name" class="size-9 shrink-0 rounded-md object-cover" />
			<div class="flex min-w-0 flex-col">
				<span class="truncate text-base font-medium text-ink-gray-8">{{ boot.brand_name }}</span>
				<span class="truncate text-sm text-ink-gray-6">{{ boot.full_name }}</span>
			</div>
		</div>
		<section v-for="option in options" :key="option.label" class="space-y-1">
			<h2 v-if="option.submenu" class="text-xs font-semibold uppercase tracking-wide text-ink-gray-6">{{ option.label }}</h2>
			<button
				v-for="row in option.submenu || [option]"
				:key="row.label"
				type="button"
				class="flex min-h-11 w-full items-center gap-2 rounded-md border border-outline-gray-2 bg-surface-base px-3 text-start text-sm text-ink-gray-9 hover:bg-surface-gray-1"
				:data-row="row.label"
				:data-selected="row.selected ? 'yes' : undefined"
				@click="row.onClick"
			>
				<component :is="row.icon" v-if="typeof row.icon === 'function'" />
				<span v-else-if="row.icon" :class="[row.icon, 'size-4 text-ink-gray-6']" />
				<span class="flex-1">{{ row.label }}</span>
				<span v-if="row.selected" class="lucide-check size-4 text-ink-gray-7" />
			</button>
		</section>
	</div>
</template>

<script setup>
import { useHost } from "../../../shared/host.js";
import { useUserMenu } from "../lib/user_menu.js";

const boot = useHost().boot;
const { options } = useUserMenu();
</script>
