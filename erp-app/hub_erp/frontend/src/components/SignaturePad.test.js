import { mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

import SignaturePad from "./SignaturePad.vue";

const PICTURE = "data:image/png;base64,iVBORw0KGgo=";

// jsdom has no canvas: a pen that records where it was moved, and a picture to hand back.
let pen;
beforeEach(() => {
	pen = { scale: vi.fn(), beginPath: vi.fn(), moveTo: vi.fn(), lineTo: vi.fn(), stroke: vi.fn(), clearRect: vi.fn() };
	HTMLCanvasElement.prototype.getContext = () => pen;
	HTMLCanvasElement.prototype.toDataURL = vi.fn(() => PICTURE);
});

const stroke = async (canvas) => {
	await canvas.trigger("pointerdown", { clientX: 5, clientY: 5, pointerId: 1 });
	await canvas.trigger("pointermove", { clientX: 40, clientY: 20, pointerId: 1 });
	await canvas.trigger("pointerup", { pointerId: 1 });
};

describe("the signature pad", () => {
	it("gives the picture as a PNG data URL when the finger lifts, and draws the line it followed", async () => {
		const wrapper = mount(SignaturePad);
		await stroke(wrapper.get("canvas"));

		expect(wrapper.emitted("update:modelValue")).toEqual([[PICTURE]]);
		expect(pen.moveTo).toHaveBeenCalledWith(5, 5);
		expect(pen.lineTo).toHaveBeenCalledWith(40, 20);
		expect(HTMLCanvasElement.prototype.toDataURL).toHaveBeenCalledWith("image/png");
	});

	it("draws nothing while the finger is up", async () => {
		const wrapper = mount(SignaturePad);
		await wrapper.get("canvas").trigger("pointermove", { clientX: 40, clientY: 20 });

		expect(pen.lineTo).not.toHaveBeenCalled();
		expect(wrapper.emitted("update:modelValue")).toBeUndefined();
	});

	it("is cleared with Clear, which gives an empty text, and Clear is off while the pad is empty", async () => {
		const wrapper = mount(SignaturePad, { props: { modelValue: "" } });
		const clear = () => wrapper.findAll("button").find((button) => button.text() === "Clear");
		expect(clear().attributes("disabled")).toBeDefined();

		await wrapper.setProps({ modelValue: PICTURE });
		expect(clear().attributes("disabled")).toBeUndefined();
		await clear().trigger("click");

		expect(pen.clearRect).toHaveBeenCalled();
		expect(wrapper.emitted("update:modelValue")).toEqual([[""]]);
	});
});
