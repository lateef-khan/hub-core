import { createContext, useContext } from "react";

import type { FeedbackSettings } from "@/api/types.gen";

import type { FeedbackApi } from "./types/feedback-api.type";

/** What the thumbs need, present only where the host keeps votes. */
export type FeedbackContextValue = {
  api: FeedbackApi;
  settings: FeedbackSettings;
};

/** `null` where the host keeps no votes (or has not yet said): no thumbs are drawn. */
export const FeedbackContext = createContext<FeedbackContextValue | null>(null);

/** The feedback the open chat may give, or `null` when it may give none. */
export const useFeedback = () => useContext(FeedbackContext);
