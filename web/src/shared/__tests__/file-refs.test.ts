import { describe, expect, it } from "vitest";

import { fileHref, fileNameOf } from "../utils/file-refs.util";

describe("fileRefs", () => {
  it("reads back the name a reference was made from, whatever it holds", () => {
    for (const name of ["rows.csv", "chart one.png", "a#b:c%d (1).txt"]) {
      expect(fileNameOf(fileHref(name))).toBe(name);
    }
  });

  it("is not a reference when the href is anything else", () => {
    expect(fileNameOf("https://example.test/file/x")).toBeNull();
    expect(fileNameOf("#top")).toBeNull();
    expect(fileNameOf(null)).toBeNull();
  });

  it("refuses a reference that names nothing, a directory, a path, or a bad escape", () => {
    for (const href of [
      "#file/",
      "#file/.",
      "#file/..",
      "#file/a%2Fb",
      "#file/..%2Fx",
      "#file/%E0%A4%A",
    ]) {
      expect(fileNameOf(href)).toBeNull();
    }
  });

  it("reads the file name out of an AgentCore file door", () => {
    // The reference AgentCore's history route hands back for an upload (AgentCore PR 41, S2).
    expect(
      fileNameOf("http://127.0.0.1:5199/agui/threads/thread-live-1/files/in-4eaddd5fddf64364.png"),
    ).toBe("in-4eaddd5fddf64364.png");
  });

  it("is not a door when the path only looks like one", () => {
    expect(fileNameOf("http://host.test/agui/threads/t/files/a.png/link")).toBeNull();
    expect(fileNameOf("http://host.test/agui/threads/t/files/..%2Fa.png")).toBeNull();
    expect(fileNameOf("/agui/threads/t/files/a.png")).toBeNull();
  });

  it("keeps a bracket or a parenthesis from ending a markdown link", () => {
    expect(fileHref("a).xlsx")).toBe("#file/a%29.xlsx");
  });
});
