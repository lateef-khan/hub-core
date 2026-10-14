import type { ReactNode } from "react";

export type WidgetAppProps = {
  /** What the panel shows before the Visitor has said anything. */
  welcome: ReactNode;
  /** The `localStorage` entry the Visitor's key is kept under. Defaults to `hub.visitor`. */
  visitorKey?: string | undefined;
  /** The header the key goes up in. Defaults to `X-Hub-Visitor`. */
  visitorHeader?: string | undefined;
  /**
   * The public AG-UI route. Defaults to the page's `data-agentcore-endpoint`, then to
   * `/v1/public/main/agui`.
   */
  endpoint?: string | undefined;
};
