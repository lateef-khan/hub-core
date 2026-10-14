import { useEffect, useState } from "react";

import type { Client } from "@/api/client";
import { createApiClient } from "@/shared/api-client";

import { useHubAuth } from "../hub-auth-provider";

/**
 * A generated-client `Client` that sends with the signed-in `fetch`.
 *
 * The client is made once and keeps its identity for the life of the component, so a Caller object
 * that changes (a session refetch, say) rebuilds neither the client nor the effects that depend on
 * it. When the provider's `fetch` changes, the same client is pointed at the new one; this effect
 * is declared before any effect of the caller's, so the first request already uses it.
 */
export function useHubApiClient(): Client {
  const { fetch } = useHubAuth();
  const [client] = useState(() => createApiClient(fetch));

  useEffect(() => {
    client.setConfig({ fetch });
  }, [client, fetch]);

  return client;
}
