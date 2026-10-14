/**
 * The Hub's tile list: fetched once from the server, and retried on request rather than left as an
 * unhandled rejection when the fetch fails outright.
 */
import { useCallback, useEffect, useRef, useState } from "react";

import { listHubApps, type HubTile } from "@/api/hubApi";
import { useHubAuth } from "@/auth/HubAuthProvider";

export interface UseHubTiles {
  readonly tiles: readonly HubTile[];
  readonly tilesLoaded: boolean;
  readonly loadFailed: boolean;
  retryLoadingApps: () => void;
}

export function useHubTiles(): UseHubTiles {
  const { fetch } = useHubAuth();
  const send = useRef(fetch);
  const [tiles, setTiles] = useState<HubTile[]>([]);
  const [tilesLoaded, setTilesLoaded] = useState(false);
  const [loadFailed, setLoadFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    send.current = fetch;
  }, [fetch]);

  useEffect(() => {
    let cancelled = false;

    void (async () => {
      try {
        const data = await listHubApps(send.current);
        if (cancelled) return;
        setTiles(data.tiles);
        setTilesLoaded(true);
      } catch {
        if (cancelled) return;
        setLoadFailed(true);
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [attempt]);

  const retryLoadingApps = useCallback(() => {
    setLoadFailed(false);
    setAttempt((n) => n + 1);
  }, []);

  return { tiles, tilesLoaded, loadFailed, retryLoadingApps };
}
