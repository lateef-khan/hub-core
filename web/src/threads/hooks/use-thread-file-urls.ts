import { useMemo } from "react";
import { useAuiState } from "@assistant-ui/react";
import { useQueries, type UseQueryResult } from "@tanstack/react-query";

import { useHubAuth } from "@/auth/hub-auth-provider";

import { fetchThreadFileUrl } from "../api/thread-files";

/**
 * How long a link counts as fresh. The host's lives five minutes, so a picture that mounts later
 * than this asks again rather than draw from a link about to expire.
 */
const FreshForMs = 4 * 60_000;

/** How long a link nobody is drawing stays held. */
const HeldForMs = 20_000;

/** What each query came to: its link, `null` when refused, `undefined` while being asked for. */
const answers = (results: UseQueryResult<string>[]): (string | null | undefined)[] =>
  results.map((result) => (result.isError ? null : result.data));

/**
 * The links to some files of the current thread, minted when first needed and shared by everything
 * that draws the same file at the same time. A picture on screen never refetches its link.
 *
 * @param asked The files' names.
 * @returns For each name asked and answered: its link, or `null` when the host refused. A name
 * still being asked for is absent.
 */
export function useThreadFileUrls(asked: readonly string[]): ReadonlyMap<string, string | null> {
  // Callers build the list inline, so it is a new array every render; the names are what matter.
  const key = JSON.stringify(asked);
  const names = useMemo(() => JSON.parse(key) as string[], [key]);
  const remoteId = useAuiState((s) => s.threadListItem.remoteId);
  const { fetch: send } = useHubAuth();

  const settled = useQueries({
    queries: names.map((name) => ({
      queryKey: ["thread-file-url", remoteId, name],
      queryFn: () => fetchThreadFileUrl(send, remoteId ?? "", name),
      enabled: remoteId != null,
      staleTime: FreshForMs,
      gcTime: HeldForMs,
      refetchOnWindowFocus: false,
      retry: false,
    })),
    combine: answers,
  });

  return useMemo(
    () =>
      new Map(
        names.flatMap((name, at): [string, string | null][] => {
          const answer = settled[at];
          return answer === undefined ? [] : [[name, answer]];
        }),
      ),
    [names, settled],
  );
}
