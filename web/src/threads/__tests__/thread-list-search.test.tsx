import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";

import { ThreadListSearch } from "@/components/assistant-ui/thread-list";

afterEach(cleanup);

test("the search box keeps its icon-side padding even when the host page styles inputs", () => {
  render(<ThreadListSearch value="" onValueChange={() => {}} />);

  // A host's unlayered `input` rule beats Tailwind's layered `ps-8`; only `!` wins over it.
  expect(screen.getByRole("searchbox", { name: "Search threads" }).className).toContain("ps-8!");
});
