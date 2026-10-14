import { HubVisitorProvider } from "@/auth/HubAuthProvider";
import { LauncherBubble } from "@/components/assistant-ui/elements/launcher-bubble";
import { Hidden, Thread, type ThreadComponents } from "@/components/assistant-ui/thread";
import { Popover, PopoverClose, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { TooltipProvider } from "@/components/ui/tooltip";
import { TypingReporter } from "@/features/handoff/TypingReporter";
import { AssistantRuntimeProvider } from "@assistant-ui/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { XIcon } from "lucide-react";
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { readVisitorKey, shareVisitorKey, visitorFetch } from "./api/visitorIdentity";
import { connectWidgetChat } from "./api/widgetChat";
import { HandoffBanner } from "./components/HandoffBanner";
import { useWidgetRuntime } from "./hooks/useWidgetRuntime";
import { useWidgetSocket } from "./hooks/useWidgetSocket";

/**
 * The embeddable form of the chat: a bubble on someone else's page that opens into a panel.
 */

/** The panel itself, in CSS pixels. The frame below is sized to hold this plus the bubble. */
const PANEL = { width: 384, height: 600 } as const;

/** What the panel needs around it: the page padding, the gap to the bubble, and the bubble. */
const CHROME = { width: 24, height: 24 + 10 + 48 } as const;

/** The size the frame should be, in CSS pixels, for each state. */
const SIZE = {
  closed: { width: 96, height: 96 },
  open: {
    width: PANEL.width + CHROME.width,
    height: PANEL.height + CHROME.height,
  },
} as const;

type Phase = "closed" | "open";

/**
 * Tells the host page how much room to give the frame.
 */
function useFrameSize(phase: Phase) {
  useEffect(() => {
    const size = SIZE[phase];
    window.parent?.postMessage({ source: "agentcore-widget", type: "resize", ...size }, "*");
  }, [phase]);
}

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

/**
 * The Visitor's chat. Needs no sign-in: every request names the Visitor by key instead, and the
 * Hub parts under it send with that.
 */
export function WidgetApp({
  welcome,
  visitorKey = "hub.visitor",
  visitorHeader = "X-Hub-Visitor",
  endpoint,
}: WidgetAppProps) {
  // Built once: the key is read per request, so nothing here goes stale.
  const [{ route, send, start }] = useState(() => {
    const read = () => readVisitorKey(visitorKey);
    const sendAs = visitorFetch(read, visitorHeader);

    return {
      route:
        endpoint || document.documentElement.dataset.agentcoreEndpoint || "/v1/public/main/agui",
      send: sendAs,
      start: connectWidgetChat(sendAs, read()),
    };
  });

  // The pages of history the reader scrolls up for, once read.
  const [queryClient] = useState(
    () => new QueryClient({ defaultOptions: { queries: { staleTime: Infinity, retry: 1 } } }),
  );

  const components = useMemo<ThreadComponents>(
    () => ({
      Welcome: () => welcome,
      dockComposer: true,
      ToolGroup: Hidden,
      ToolFallback: Hidden,
      Sources: Hidden,
      Timing: Hidden,
    }),
    [welcome],
  );

  // Handed to the embedding page on every start, so its cookie follows the last visit.
  useEffect(() => shareVisitorKey(readVisitorKey(visitorKey)), [visitorKey]);

  const widget = useWidgetRuntime(route, start, send);
  const [phase, setPhase] = useState<Phase>("closed");
  const [unread, setUnread] = useState(0);
  const [bounceKey, setBounceKey] = useState(0);
  const isOpen = phase === "open";

  const { typing } = useWidgetSocket({
    widget,
    onMessage: () => {
      if (phase === "closed") {
        setUnread((n) => n + 1);
        setBounceKey((k) => k + 1);
      }
    },
  });

  useFrameSize(phase);

  const onOpenChange = (next: boolean) => {
    setPhase(next ? "open" : "closed");
    if (next) setUnread(0);
  };

  return (
    <HubVisitorProvider fetch={send}>
      <AssistantRuntimeProvider runtime={widget.runtime}>
        <QueryClientProvider client={queryClient}>
          <TooltipProvider>
            <Popover open={isOpen} onOpenChange={onOpenChange}>
              <div className="flex h-dvh w-full items-end justify-end p-3">
                <PopoverTrigger asChild>
                  <div>
                    <LauncherBubble open={isOpen} unread={unread} bounceKey={bounceKey} />
                  </div>
                </PopoverTrigger>

                <PopoverContent
                  onOpenAutoFocus={(event) => event.preventDefault()}
                  style={{ height: PANEL.height, width: PANEL.width }}
                  className="flex flex-col overflow-hidden p-0"
                >
                  <PopoverClose
                    aria-label="Close chat"
                    className="hover:bg-accent absolute end-2 top-2 z-10 rounded-full p-1.5"
                  >
                    <XIcon className="size-4" />
                  </PopoverClose>
                  <HandoffBanner state={widget.desk} typing={typing} />
                  <div className="min-h-0 flex-1">
                    <Thread components={components} olderMessages={widget.older} />
                  </div>
                  <TypingReporter sayTyping={widget.sayTyping} />
                </PopoverContent>
              </div>
            </Popover>
          </TooltipProvider>
        </QueryClientProvider>
      </AssistantRuntimeProvider>
    </HubVisitorProvider>
  );
}
