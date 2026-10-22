import type { FeedbackAdapter } from "@assistant-ui/react";

/** What assistant-ui hands its feedback adapter when a thumb is pressed. */
export type SubmittedFeedback = Parameters<FeedbackAdapter["submit"]>[0];

/**
 * The seam between the runtime and the thumbs.
 *
 * The runtime is made above the providers, so its feedback adapter cannot reach the host's api or the query
 * cache. The adapter is made first, and `FeedbackProvider` attaches what keeps the votes when the host turns the
 * thumbs on. Until then (or where the host keeps no votes) a press is dropped.
 */
export type FeedbackSink = {
  /** Gives this to the runtime as its `feedback` adapter. */
  readonly adapter: FeedbackAdapter;
  /** Sets what keeps the votes. Returns the function that lets go of it. */
  attach(keep: (feedback: SubmittedFeedback) => void): () => void;
};

/** Makes a sink with nothing attached. */
export function createFeedbackSink(): FeedbackSink {
  let keeper: ((feedback: SubmittedFeedback) => void) | null = null;

  return {
    adapter: { submit: (feedback) => keeper?.(feedback) },
    attach: (keep) => {
      keeper = keep;
      return () => {
        if (keeper === keep) keeper = null;
      };
    },
  };
}
