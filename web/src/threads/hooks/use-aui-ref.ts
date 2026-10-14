import { useAui } from "@assistant-ui/react";
import { useRef, useEffect } from "react";

/**
 * Holds the current `aui` in a ref.
 *
 * Not `useEffectEvent`: the history adapter's `load` runs during render, before an effect has had a
 * chance to fire, so what it reads has to be a ref rather than a closed-over value.
 *
 * @returns A ref that always holds the latest `aui`.
 */
export function useAuiRef() {
  const aui = useAui();
  const ref = useRef(aui);

  useEffect(() => {
    ref.current = aui;
  });

  return ref;
}
