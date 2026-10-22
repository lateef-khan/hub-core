import { expect, test } from "vitest";

import { decodeDetails, encodeDetails } from "../utils/feedback-details.util";

test("the picks and the note survive the trip through the one comment string", () => {
  const comment = encodeDetails({
    reasons: ["Wrong part", "Missing info"],
    note: "It is the 6mm belt",
  });

  expect(decodeDetails(comment)).toEqual({
    reasons: ["Wrong part", "Missing info"],
    note: "It is the 6mm belt",
  });
});

test("saying nothing makes no comment", () => {
  expect(encodeDetails({ reasons: [], note: "  " })).toBeUndefined();
  expect(decodeDetails(undefined)).toEqual({ reasons: [], note: "" });
});

test("a comment written by anything else is read as the note", () => {
  expect(decodeDetails("plain words")).toEqual({ reasons: [], note: "plain words" });
  expect(decodeDetails('{"reasons":"x","note":1}')).toEqual({
    reasons: [],
    note: '{"reasons":"x","note":1}',
  });
});
