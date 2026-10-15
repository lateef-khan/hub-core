"use client";

import { Renderer, type ActionEvent } from "@openuidev/react-lang";
import type { FC } from "react";
import { hubChatLibrary } from "./hub-chat-library";

type OpenUIRendererProps = {
  response: string;
  isStreaming: boolean;
  onAction: (event: ActionEvent) => void;
  initialState?: Record<string, unknown> | undefined;
  onStateUpdate?: ((state: Record<string, unknown>) => void) | undefined;
};

/**
 * The heavy OpenUI draw call, alone in this module so the thread's initial
 * chunk never contains `@openuidev/react-ui`. Loaded through `React.lazy`
 * from `openui-message`; the wrapper there stays light (`@assistant-ui/react`
 * hooks and the markdown fallback, both already in the initial chunk) and
 * owns the click-to-turn logic.
 */
const OpenUIRenderer: FC<OpenUIRendererProps> = ({
  response,
  isStreaming,
  onAction,
  initialState,
  onStateUpdate,
}) => (
  <Renderer
    response={response}
    library={hubChatLibrary}
    isStreaming={isStreaming}
    onAction={onAction}
    initialState={initialState}
    onStateUpdate={onStateUpdate}
  />
);

export default OpenUIRenderer;
