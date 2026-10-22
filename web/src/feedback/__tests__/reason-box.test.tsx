import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { ReasonBox } from "../components/reason-box";

afterEach(cleanup);

function setup(props: Partial<Parameters<typeof ReasonBox>[0]> = {}) {
  const handlers = { onSend: vi.fn(), onCancel: vi.fn() };
  render(<ReasonBox initial={undefined} noteMaxLength={20} {...handlers} {...props} />);
  return handlers;
}

test("it asks what was wrong, with the three quick picks unpicked", () => {
  setup();

  expect(screen.getByText("What was wrong?")).toBeTruthy();
  for (const pick of ["Wrong answer", "Missing info", "Wrong part"]) {
    expect(screen.getByRole("button", { name: pick }).getAttribute("aria-pressed")).toBe("false");
  }
});

test("the picks and the note are sent together, and a pick can be undone", () => {
  const { onSend } = setup();

  fireEvent.click(screen.getByRole("button", { name: "Wrong part" }));
  fireEvent.click(screen.getByRole("button", { name: "Missing info" }));
  fireEvent.click(screen.getByRole("button", { name: "Missing info" }));
  fireEvent.change(screen.getByLabelText("Tell us more"), {
    target: { value: "It is the 6mm belt" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Send" }));

  expect(onSend).toHaveBeenCalledExactlyOnceWith(["Wrong part"], "It is the 6mm belt");
});

test("the note shows how much of its limit is used, and holds at the limit", () => {
  setup({ noteMaxLength: 10 });
  const note = screen.getByLabelText("Tell us more") as HTMLTextAreaElement;

  expect(note.maxLength).toBe(10);
  expect(screen.getByText("0 / 10")).toBeTruthy();

  fireEvent.change(note, { target: { value: "belt" } });
  expect(screen.getByText("4 / 10")).toBeTruthy();

  // A paste past the limit is cut to it, in browsers that ignore the attribute for scripted input too.
  fireEvent.change(note, { target: { value: "0123456789ABC" } });
  expect(note.value).toBe("0123456789");
  expect(screen.getByText("10 / 10")).toBeTruthy();
});

test("cancelling sends nothing", () => {
  const { onSend, onCancel } = setup();

  fireEvent.click(screen.getByRole("button", { name: "Cancel" }));

  expect(onCancel).toHaveBeenCalledOnce();
  expect(onSend).not.toHaveBeenCalled();
});

test("it starts from what was said before", () => {
  setup({ initial: { rating: "down", reasons: ["Wrong part"], note: "6mm" } });

  expect(screen.getByRole("button", { name: "Wrong part" }).getAttribute("aria-pressed")).toBe(
    "true",
  );
  expect((screen.getByLabelText("Tell us more") as HTMLTextAreaElement).value).toBe("6mm");
  expect(screen.getByText("3 / 20")).toBeTruthy();
});
