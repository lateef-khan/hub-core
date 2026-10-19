import { afterEach, beforeEach, describe, expect, test } from "vitest";

import embedSource from "../embed.js?raw";

const Host = "https://hub.example.test";

/** Runs the loader as a browser does, from a script tag with these attributes. */
function runEmbed(attributes: Record<string, string> = {}) {
  const script = document.createElement("script");
  script.src = `${Host}/chat/embed.js`;
  for (const [name, value] of Object.entries(attributes)) script.setAttribute(name, value);

  Object.defineProperty(document, "currentScript", { value: script, configurable: true });
  new Function(embedSource)();
}

function frame(): HTMLIFrameElement | null {
  return document.querySelector("iframe[data-agentcore-widget]");
}

function widgetPosts(data: unknown, origin = Host) {
  window.dispatchEvent(new MessageEvent("message", { data, origin }));
}

beforeEach(() => {
  document.cookie.split(";").forEach((pair) => {
    document.cookie = `${pair.split("=")[0]}=; max-age=0; path=/`;
  });
});

afterEach(() => {
  frame()?.remove();
  Reflect.deleteProperty(document, "currentScript");
});

describe("embed.js", () => {
  test("puts the widget page from the script's own folder in a frame on the corner of the page", () => {
    runEmbed();

    expect(frame()!.getAttribute("src")).toBe(`${Host}/chat/widget.html`);
    expect(frame()!.style.position).toBe("fixed");
  });

  test("hands the frame the visitor's key from the cookie, under the default name", () => {
    document.cookie = "hub_visitor=key_1-A; path=/";

    runEmbed();

    expect(frame()!.getAttribute("src")).toBe(`${Host}/chat/widget.html#visitor=key_1-A`);
  });

  test("reads and keeps the cookie under the name the tag gives", () => {
    document.cookie = "acme_visitor=key_2; path=/";
    document.cookie = "hub_visitor=other; path=/";

    runEmbed({ "data-visitor-cookie": "acme_visitor" });
    widgetPosts({ source: "agentcore-widget", type: "visitor", key: "key_3" });

    expect(frame()!.getAttribute("src")).toBe(`${Host}/chat/widget.html#visitor=key_2`);
    expect(document.cookie).toContain("acme_visitor=key_3");
  });

  test("drops a cookie that is not a key the host accepts", () => {
    document.cookie = "hub_visitor=not a key!; path=/";

    runEmbed();

    expect(frame()!.getAttribute("src")).toBe(`${Host}/chat/widget.html`);
  });

  test("resizes the frame to what the widget asks, never past the window", () => {
    runEmbed();

    widgetPosts({ source: "agentcore-widget", type: "resize", width: 380, height: 99999 });

    expect(frame()!.style.width).toBe("380px");
    expect(frame()!.style.height).toBe(`${window.innerHeight - 8}px`);
  });

  test("listens only to its own widget: another origin or another source changes nothing", () => {
    runEmbed();
    const before = frame()!.style.width;

    widgetPosts(
      { source: "agentcore-widget", type: "resize", width: 380, height: 500 },
      "https://evil.example.test",
    );
    widgetPosts({ source: "something-else", type: "resize", width: 380, height: 500 });
    widgetPosts({ source: "agentcore-widget", type: "visitor", key: "bad key!" });

    expect(frame()!.style.width).toBe(before);
    expect(document.cookie).not.toContain("hub_visitor");
  });

  test("adds the frame once", () => {
    runEmbed();
    runEmbed();

    expect(document.querySelectorAll("iframe[data-agentcore-widget]")).toHaveLength(1);
  });
});
