import type { ThreadMessageLike } from "@assistant-ui/react";

/** A message the widget holds, with the id the widget gave it. */
export type Held = ThreadMessageLike & { readonly id: string };
