import type { Client } from "@/api/client";
import { clearFeedback, getFeedbackSettings, listFeedback, saveFeedback } from "@/api/sdk.gen";

import type { FeedbackApi } from "../types/feedback-api.type";

/**
 * Binds the feedback routes to one client.
 *
 * @param client The client that sends: the signed-in one, or a test's.
 * @returns The api the thumbs run on.
 */
export function createFeedbackApi(client: Client): FeedbackApi {
  return {
    settings: async () => (await getFeedbackSettings({ client, throwOnError: true })).data,

    list: async (threadId) =>
      (await listFeedback({ client, throwOnError: true, path: { remoteId: threadId } })).data.votes,

    save: async (threadId, messageId, body) => {
      await saveFeedback({
        client,
        throwOnError: true,
        path: { remoteId: threadId, messageId },
        body,
      });
    },

    clear: async (threadId, messageId) => {
      await clearFeedback({
        client,
        throwOnError: true,
        path: { remoteId: threadId, messageId },
      });
    },
  };
}
