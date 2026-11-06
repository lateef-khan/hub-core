<!-- License: MIT -->
<!-- The button at the top of the sidebar (and of a phone's screen): the company's logo and name, and the person's name. It opens the
user menu (lib/user_menu.js): Apps (the staff screen first, then the other apps), Theme, and Log out. A person who is not a staff user (a
contractor) has only Log out, as Frappe Helpdesk's customers do. A contractor user's phone has the menu on its More screen instead. -->
<template>
	<Dropdown :options="options" match-trigger-width>
		<template #default="{ open }">
			<button
				type="button"
				class="flex h-12 w-full items-center gap-2 rounded-md px-2 text-start duration-300 ease-in-out"
				:class="open ? 'bg-surface-elevation-2 shadow-sm' : 'hover:bg-surface-gray-3'"
				data-brand
			>
				<img v-if="boot.brand_logo" :src="boot.brand_logo" :alt="boot.brand_name" class="size-7 shrink-0 rounded-md object-cover" />
				<span class="flex min-w-0 flex-1 flex-col">
					<span class="truncate text-base-medium leading-tighter text-ink-gray-8">{{ boot.brand_name }}</span>
					<span class="mt-0.5 truncate text-sm leading-tighter text-ink-gray-6">{{ boot.full_name }}</span>
				</span>
				<span class="lucide-chevron-down size-4 text-ink-gray-7" />
			</button>
		</template>
	</Dropdown>
</template>

<script setup>
import { Dropdown } from "frappe-ui";

import { useHost } from "../../../shared/host.js";
import { useUserMenu } from "../lib/user_menu.js";

const boot = useHost().boot;
const { options } = useUserMenu();
</script>
