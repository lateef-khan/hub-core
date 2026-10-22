import { useQuery } from "@tanstack/react-query";
import { useMemo, type ReactNode } from "react";

import { useHubApiClient } from "@/auth/hooks/use-hub-api-client";

import { createFeedbackApi } from "../api/feedback-api";
import { FeedbackContext } from "../feedback-context";

/**
 * Turns the thumbs on where the host keeps votes.
 *
 * It asks the host once what a vote may carry. A host with no answer feedback store maps no route, so the answer is a
 * refusal, and the thumbs stay off: a refused or failed ask is the same as "no".
 */
export function FeedbackProvider({ children }: { children: ReactNode }) {
  const client = useHubApiClient();
  const api = useMemo(() => createFeedbackApi(client), [client]);

  const { data: settings } = useQuery({
    queryKey: ["feedback", "settings"],
    queryFn: () => api.settings(),
    retry: false,
    staleTime: Infinity,
  });

  const value = useMemo(() => (settings ? { api, settings } : null), [api, settings]);

  return <FeedbackContext.Provider value={value}>{children}</FeedbackContext.Provider>;
}
