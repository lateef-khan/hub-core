import { useMemo } from "react";

import type { Client } from "@/api/client";
import { createApiClient } from "@/lib/apiClient";

import { useHubAuth } from "./HubAuthProvider";

/**
 * A generated-client `Client` that sends with the signed-in `fetch`.
 *
 * It is made again only when the provider's `fetch` changes, which is when the provider's token
 * source, Caller, or callbacks do. The Implementation passes stable ones.
 */
export function useHubApiClient(): Client {
  const { fetch } = useHubAuth();

  return useMemo(() => createApiClient(fetch), [fetch]);
}
