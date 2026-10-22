<!-- License: MIT -->
<!-- The customer's signature: a canvas the finger draws on. It gives the picture as a PNG data URL, what the Task's Signature field
keeps, or an empty text when the pad is empty. -->
<template>
	<div>
		<canvas
			ref="canvas"
			class="h-40 w-full touch-none rounded-lg border border-outline-gray-2 bg-surface-white"
			role="img"
			:aria-label="__('Signature pad')"
			@pointerdown="begin"
			@pointermove="draw"
			@pointerup="end"
			@pointercancel="end"
		/>
		<div class="mt-1 flex items-center justify-between">
			<span class="text-xs text-ink-gray-5">{{ __("Sign with a finger") }}</span>
			<Button variant="ghost" size="sm" :label="__('Clear')" :disabled="!modelValue" @click="clear" />
		</div>
	</div>
</template>

<script setup>
import { Button } from "frappe-ui";
import { onMounted, ref } from "vue";

import { __ } from "../../../shared/i18n.js";

defineProps({ modelValue: { type: String, default: "" } });
const emit = defineEmits(["update:modelValue"]);

const canvas = ref(null);
let pen = null;
let drawing = false;

onMounted(() => {
	const scale = window.devicePixelRatio || 1;
	const box = canvas.value.getBoundingClientRect();
	canvas.value.width = Math.round(box.width * scale);
	canvas.value.height = Math.round(box.height * scale);
	pen = canvas.value.getContext("2d");
	pen.scale(scale, scale);
	pen.lineWidth = 2.5;
	pen.lineCap = "round";
	pen.lineJoin = "round";
	pen.strokeStyle = "#171717";
});

function point(event) {
	const box = canvas.value.getBoundingClientRect();
	return [event.clientX - box.left, event.clientY - box.top];
}

function begin(event) {
	drawing = true;
	canvas.value.setPointerCapture?.(event.pointerId);
	pen.beginPath();
	pen.moveTo(...point(event));
}

function draw(event) {
	if (!drawing) return;
	pen.lineTo(...point(event));
	pen.stroke();
}

function end() {
	if (!drawing) return;
	drawing = false;
	emit("update:modelValue", canvas.value.toDataURL("image/png"));
}

function clear() {
	const box = canvas.value.getBoundingClientRect();
	pen.clearRect(0, 0, box.width, box.height);
	emit("update:modelValue", "");
}
</script>
