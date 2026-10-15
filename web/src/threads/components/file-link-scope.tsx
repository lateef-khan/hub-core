import { createContext, useCallback, useContext, useState, type FC, type ReactNode } from "react";
import { useAuiState } from "@assistant-ui/react";

import { useHubAuth } from "@/auth/hub-auth-provider";
import { HostRefusedError } from "@/shared/api-client";
import { fileNameOf } from "@/shared/utils/file-refs.util";

import { openThreadFile, PopupBlockedError } from "../api/thread-files";

type OpenFile = (name: string) => void;

const OpenFileContext = createContext<OpenFile | null>(null);

/**
 * Opens a file of the current thread. Anything that offers a file to click calls this, inside a
 * {@link FileLinkScope}.
 */
export function useOpenFile(): OpenFile {
  const open = useContext(OpenFileContext);
  if (open === null) throw new Error("useOpenFile needs a FileLinkScope above it.");

  return open;
}

function describe(error: unknown): string {
  if (error instanceof PopupBlockedError) {
    return "Your browser blocked the new tab. Allow pop-ups for this site and try again.";
  }

  return error instanceof HostRefusedError && error.status === 404
    ? "That file is no longer available."
    : "The file could not be opened. Try again.";
}

/**
 * Makes every file reference inside it clickable, once for the whole thread.
 *
 * A reference is an anchor whose href names a file (see `file-refs.util.ts`), however it got there: markdown
 * text, an OpenUI card, a download row. A capturing handler here takes the click, or the middle
 * click, before the renderer's own, so no renderer needs to know files exist. Code that opens files
 * on its own terms, such as an OpenUI action, uses {@link useOpenFile}.
 *
 * A refusal is shown as a line over the foot of the thread until the next open succeeds.
 */
export const FileLinkScope: FC<{ children: ReactNode }> = ({ children }) => {
  const remoteId = useAuiState((s) => s.threadListItem.remoteId);
  const { fetch: send } = useHubAuth();
  const [problem, setProblem] = useState<string | null>(null);

  const open = useCallback<OpenFile>(
    (name) => {
      if (remoteId == null) {
        setProblem(describe(null));
        return;
      }

      openThreadFile(send, remoteId, name).then(
        () => setProblem(null),
        (error: unknown) => setProblem(describe(error)),
      );
    },
    [send, remoteId],
  );

  const take = (event: React.MouseEvent) => {
    const name = fileNameOf((event.target as Element).closest("a")?.getAttribute("href"));
    if (name === null) return;

    event.preventDefault();
    event.stopPropagation();
    open(name);
  };

  return (
    <OpenFileContext value={open}>
      <div
        className="contents"
        onClickCapture={take}
        onAuxClickCapture={(event) => {
          if (event.button === 1) take(event);
        }}
      >
        {children}
      </div>
      {problem && (
        <p
          role="alert"
          className="bg-popover text-destructive border-border fixed bottom-24 left-1/2 z-50 -translate-x-1/2 rounded-md border px-3 py-1.5 text-xs shadow-md"
        >
          {problem}
        </p>
      )}
    </OpenFileContext>
  );
};
