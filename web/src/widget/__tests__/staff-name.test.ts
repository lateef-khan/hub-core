import { describe, expect, it } from "vitest";

import { staffName } from "../utils/staff-name.util.ts";

/*
 * Chatwoot's `available_name` is the display name when one is set and the account name when not
 * (UserAttributeHelpers#available_name, 4.18.0). Hub Core applies the same rule in
 * StaffName.cs, with the same cases.
 */

describe("staffName", () => {
  it.each([
    ["Matthew Hsu", "Matthew Hsu", "Matthew"],
    ["Matthew Hsu", "Matt", "Matt"],
    ["Matthew Hsu", undefined, "Matthew"],
    ["  Matthew   Hsu ", "  Matthew   Hsu ", "Matthew"],
    ["Dana", "Dana", "Dana"],
    ["", "", null],
  ])("names %j with available name %j as %j", (name, available_name, expected) => {
    expect(staffName({ type: "user", name, available_name })).toBe(expected);
  });

  it("names nobody for the agent bot, a contact, or no one", () => {
    expect(
      staffName({ type: "agent_bot", name: "Assistant", available_name: "Assistant" }),
    ).toBeNull();
    expect(staffName({ type: "contact", name: "Probe Visitor" })).toBeNull();
    expect(staffName(null)).toBeNull();
    expect(staffName(undefined)).toBeNull();
  });
});
