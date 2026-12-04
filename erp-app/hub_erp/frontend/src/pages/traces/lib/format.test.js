import { describe, expect, it } from "vitest";

import { valueCount } from "./format.js";

describe("valueCount", () => {
	it("says one value in the singular and any other count in the plural", () => {
		expect(valueCount(1)).toBe("1 value");
		expect(valueCount(0)).toBe("0 values");
		expect(valueCount(2)).toBe("2 values");
	});
});
