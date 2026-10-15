import { describe, expect, it } from "vitest";

import { resolveSandboxLinks } from "../utils/sandbox-links.util";

const links = new Set(["chart.png"]);

describe("resolveSandboxLinks", () => {
  it("points a markdown link at the kept file", () => {
    expect(resolveSandboxLinks("See [the chart](sandbox:/mnt/data/chart.png).", links)).toBe(
      "See [the chart](#file/chart.png).",
    );
  });

  it("points an inline image at the kept file", () => {
    expect(resolveSandboxLinks("![chart](sandbox:/mnt/data/chart.png)", links)).toBe(
      "![chart](#file/chart.png)",
    );
  });

  it("unwraps a link to a file the host did not keep", () => {
    expect(resolveSandboxLinks("Download [rows](sandbox:/mnt/data/rows.csv) now.", links)).toBe(
      "Download rows now.",
    );
  });

  it("turns a bare unkept link into the file name", () => {
    expect(resolveSandboxLinks("Saved to sandbox:/mnt/data/rows.csv", links)).toBe(
      "Saved to rows.csv",
    );
  });

  it("turns a bare link to a kept file into a markdown link", () => {
    expect(resolveSandboxLinks("Saved to sandbox:/mnt/data/chart.png", links)).toBe(
      "Saved to [chart.png](#file/chart.png)",
    );
  });

  it("keeps a quoted bare link a bare reference inside an OpenUI program, for an action's url", () => {
    const program = 'root = Card([Button("Get", Action([@OpenUrl("sandbox:/chart.png")]))])';
    expect(resolveSandboxLinks(program, links)).toBe(
      'root = Card([Button("Get", Action([@OpenUrl("#file/chart.png")]))])',
    );
  });

  it("offers a picture inside an OpenUI program as a link", () => {
    expect(
      resolveSandboxLinks(
        't = TextContent("![chart](sandbox:/chart.png)")\nroot = Card([t])',
        links,
      ),
    ).toBe('t = TextContent("[chart](#file/chart.png)")\nroot = Card([t])');
  });

  it("makes a quoted bare link in prose a clickable link", () => {
    expect(resolveSandboxLinks('Open "sandbox:/chart.png" now', links)).toBe(
      'Open "[chart.png](#file/chart.png)" now',
    );
  });

  it("reads the host's own form: no directory, a name percent-encoded once", () => {
    const kept = new Set(["Q3 report (final).xlsx"]);
    expect(resolveSandboxLinks("[r](sandbox:/Q3%20report%20%28final%29.xlsx)", kept)).toBe(
      "[r](#file/Q3%20report%20%28final%29.xlsx)",
    );
  });

  it("escapes brackets and backslashes in a name used as a label", () => {
    const kept = new Set(["a[1].csv"]);
    expect(resolveSandboxLinks("See sandbox:/a%5B1%5D.csv", kept)).toBe(
      "See [a\\[1\\].csv](#file/a%5B1%5D.csv)",
    );
  });

  it("escapes a quote in a name inside an OpenUI string literal", () => {
    const kept = new Set(['a"b.csv']);
    expect(
      resolveSandboxLinks('t = TextContent("see sandbox:/a%22b.csv")\nroot = Card([t])', kept),
    ).toBe('t = TextContent("see [a\\"b.csv](#file/a%22b.csv)")\nroot = Card([t])');
  });

  it("reads the angle-bracket form of a link destination, wrapped or an image", () => {
    expect(
      resolveSandboxLinks("[Sales](<sandbox:/chart.png>) ![s](<sandbox:/chart.png>)", links),
    ).toBe("[Sales](#file/chart.png) ![s](#file/chart.png)");
    expect(resolveSandboxLinks("[Sales](<sandbox:/rows.csv>)", links)).toBe("Sales");
  });

  it("reads the angle-bracket form inside an OpenUI program", () => {
    expect(
      resolveSandboxLinks(
        't = TextContent("[Sales](<sandbox:/chart.png>)")\nroot = Card([t])',
        links,
      ),
    ).toBe('t = TextContent("[Sales](#file/chart.png)")\nroot = Card([t])');
  });

  it("does not throw on a name with a bad escape", () => {
    expect(resolveSandboxLinks("[r](sandbox:/100%.csv)", links)).toBe("r");
  });

  it("leaves text with no sandbox link alone", () => {
    const text = "Nothing to see [here](https://example.test).";
    expect(resolveSandboxLinks(text, links)).toBe(text);
  });

  it("reads the name from any sandbox directory", () => {
    expect(resolveSandboxLinks("[chart](sandbox:/tmp/outputs/chart.png)", links)).toBe(
      "[chart](#file/chart.png)",
    );
  });

  it("turns a bare link in a deep directory into the file name when unkept", () => {
    expect(resolveSandboxLinks("Saved sandbox:/home/user/out/rows.csv", links)).toBe(
      "Saved rows.csv",
    );
  });

  it("reads a percent-encoded name", () => {
    expect(
      resolveSandboxLinks("[x](sandbox:/mnt/data/chart%20one.png)", new Set(["chart one.png"])),
    ).toBe("[x](#file/chart%20one.png)");
  });
});
