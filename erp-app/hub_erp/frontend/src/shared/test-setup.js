// What jsdom lacks and the components use: the framework's UI kit measures the sliding indicator of its segmented control, and the
// signature pad draws on a canvas. A test that looks at the drawing replaces the pen (SignaturePad.test.js).
import { vi } from "vitest";

// The tests need no measuring, so the observer does nothing.
globalThis.ResizeObserver ||= class {
	observe() {
		// nothing to observe in jsdom
	}
	unobserve() {
		// nothing to observe in jsdom
	}
	disconnect() {
		// nothing to observe in jsdom
	}
};

// A test file in Node's own environment (`@vitest-environment node`) has no canvas.
if (globalThis.HTMLCanvasElement) {
	HTMLCanvasElement.prototype.getContext = () => ({ scale: vi.fn(), beginPath: vi.fn(), moveTo: vi.fn(), lineTo: vi.fn(), stroke: vi.fn(), clearRect: vi.fn(), drawImage: vi.fn() });
	HTMLCanvasElement.prototype.toDataURL = () => "data:image/png;base64,iVBORw0KGgo=";
}
