import { useCallback } from "react";

import { useAuiRef } from "./use-aui-ref";

/**
 * Reads the call id a turn should run under, making the thread on the host if it has none yet.
 *
 * This is what ties a browser thread to an AgentCore call. `initialize` resolves to the id the host
 * minted, and that same id is what the run sends as its AG-UI `threadId`, so one id names
 * the thread and the call alike rather than two that have to be kept in step.
 *
 * @returns A function the runtime awaits once per turn.
 */
export function useThreadSession(): () => Promise<string> {
  const auiRef = useAuiRef();

  return useCallback(
    async () => (await auiRef.current.threadListItem.initialize()).remoteId,
    [auiRef],
  );
}
