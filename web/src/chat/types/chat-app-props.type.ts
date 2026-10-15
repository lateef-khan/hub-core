export type ChatAppProps = {
  /** What the assistant is called on the welcome screen. */
  assistantName?: string | undefined;
  /** The route the host mapped AG-UI on. Defaults to the page's `data-agentcore-endpoint`. */
  endpoint?: string | undefined;
};
