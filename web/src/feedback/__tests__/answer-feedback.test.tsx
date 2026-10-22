import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { AnswerFeedback, type AnswerFeedbackProps } from "../components/answer-feedback";

afterEach(cleanup);

function setup(props: Partial<AnswerFeedbackProps> = {}) {
  const handlers = { onRate: vi.fn(), onDetails: vi.fn(), onClear: vi.fn() };
  render(<AnswerFeedback vote={undefined} noteMaxLength={20} {...handlers} {...props} />);
  return handlers;
}

test("a thumbs up is sent the moment it is pressed", async () => {
  const { onRate } = setup();

  fireEvent.click(screen.getByRole("button", { name: "Good answer" }));

  expect(onRate).toHaveBeenCalledExactlyOnceWith("up");
  expect(screen.queryByText("What was wrong?")).toBeNull();
});

test("pressing the thumb that is already chosen takes the vote back", async () => {
  const { onClear, onRate } = setup({ vote: { rating: "up", reasons: [], note: "" } });

  const up = screen.getByRole("button", { name: "Good answer" });
  expect(up.getAttribute("aria-pressed")).toBe("true");
  fireEvent.click(up);

  expect(onClear).toHaveBeenCalledOnce();
  expect(onRate).not.toHaveBeenCalled();
});

test("a thumbs down counts at once and asks what was wrong", async () => {
  const { onRate } = setup();

  fireEvent.click(screen.getByRole("button", { name: "Bad answer" }));

  expect(onRate).toHaveBeenCalledExactlyOnceWith("down");
  expect(await screen.findByText("What was wrong?")).toBeTruthy();
  for (const pick of ["Wrong answer", "Missing info", "Wrong part"]) {
    expect(screen.getByRole("button", { name: pick }).getAttribute("aria-pressed")).toBe("false");
  }
});

test("the picks and the note are sent together, and a pick can be undone", async () => {
  const { onDetails } = setup();

  fireEvent.click(screen.getByRole("button", { name: "Bad answer" }));
  fireEvent.click(await screen.findByRole("button", { name: "Wrong part" }));
  fireEvent.click(screen.getByRole("button", { name: "Missing info" }));
  fireEvent.click(screen.getByRole("button", { name: "Missing info" }));
  fireEvent.change(screen.getByLabelText("Tell us more"), {
    target: { value: "It is the 6mm belt" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Send" }));

  expect(onDetails).toHaveBeenCalledExactlyOnceWith(["Wrong part"], "It is the 6mm belt");
  expect(screen.queryByText("What was wrong?")).toBeNull();
});

test("the note is held to the length the host allows", async () => {
  setup({ noteMaxLength: 5 });

  fireEvent.click(screen.getByRole("button", { name: "Bad answer" }));
  const note = await screen.findByLabelText("Tell us more");

  // The browser stops typing at the attribute; happy-dom does not, so the attribute is what is held.
  expect((note as HTMLTextAreaElement).maxLength).toBe(5);
});

test("cancelling closes the box and sends no details", async () => {
  const { onDetails } = setup();

  fireEvent.click(screen.getByRole("button", { name: "Bad answer" }));
  fireEvent.click(await screen.findByRole("button", { name: "Cancel" }));

  expect(onDetails).not.toHaveBeenCalled();
  expect(screen.queryByText("What was wrong?")).toBeNull();
});

test("a thumbs down already given can have its details added or edited, starting from what was said", async () => {
  const { onDetails } = setup({
    vote: { rating: "down", reasons: ["Wrong part"], note: "6mm" },
  });

  fireEvent.click(screen.getByRole("button", { name: "Edit details" }));

  expect(
    (await screen.findByRole("button", { name: "Wrong part" })).getAttribute("aria-pressed"),
  ).toBe("true");
  expect((screen.getByLabelText("Tell us more") as HTMLTextAreaElement).value).toBe("6mm");
  fireEvent.click(screen.getByRole("button", { name: "Send" }));
  expect(onDetails).toHaveBeenCalledExactlyOnceWith(["Wrong part"], "6mm");
});

test("a refused change says so", () => {
  setup({ failed: true });

  expect(screen.getByRole("alert").textContent).toBe("Could not save your feedback.");
});
