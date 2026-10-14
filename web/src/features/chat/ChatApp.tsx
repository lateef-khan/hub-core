import { Thread } from "@/components/assistant-ui/thread";
import { SidebarProvider } from "@/components/ui/sidebar";
import { TooltipProvider } from "@/components/ui/tooltip";
import { AssistantRuntimeProvider, useRemoteThreadListRuntime } from "@assistant-ui/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import type { FetchLike } from "@/lib/apiClient";
import { useHubAuth } from "@/auth/HubAuthProvider";
import { AgentCoreSidebar } from "@/features/chat/AgentCoreSidebar";
import { createThreadsApi } from "@/features/threads/api/threadsApi";
import { useAgUiThreadRuntime } from "@/features/threads/AgUiThreadRuntime";
import { createAgentCoreThreadListAdapter } from "@/features/threads/AgentCoreThreadListAdapter";
import { useThreadListOlderMessages } from "@/features/threads/useThreadListOlderMessages";
import { TooltipIconButton } from "@/components/assistant-ui/tooltip-icon-button";
import { PrinterIcon } from "lucide-react";

/**
 * The route AgentCore's AG-UI endpoint answers on.
 *
 * It is read from the page rather than compiled in, because the host can move the endpoint —
 * `MapAgentCoreHost` takes a pattern — and a rebuilt bundle should not be the price of that. The
 * route names no entry: the server picks the agent from the caller's access group.
 */
const pageEndpoint = () => document.documentElement.dataset.agentcoreEndpoint || "/v1/chat/agui";

export type ChatAppProps = {
  /** What the assistant is called on the welcome screen. */
  assistantName?: string | undefined;
  /** The route the host mapped AG-UI on. Defaults to the page's `data-agentcore-endpoint`. */
  endpoint?: string | undefined;
};

/**
 * The thread list, on the host. Built once: swapping the adapter does not reload the list, so a
 * new one per render would be a new backing store that nothing ever reads.
 *
 * The adapter outlives every render, so it asks for the signed-in fetch when it sends, through
 * `current`, rather than holding the one it was built with.
 */
function useThreadListAdapter() {
  const { fetch } = useHubAuth();

  const [{ adapter, follow }] = useState(() => {
    let current = fetch;

    return {
      adapter: createAgentCoreThreadListAdapter(
        createThreadsApi((input, init) => current(input, init)),
      ),
      follow: (next: FetchLike) => {
        current = next;
      },
    };
  });

  useEffect(() => follow(fetch), [follow, fetch]);

  return adapter;
}

/** The open thread, paging back through its history as the reader scrolls up. */
function ChatThread({ assistantName }: { assistantName: string | undefined }) {
  return (
    <div className="relative h-full">
      <TooltipIconButton
        tooltip="Print conversation"
        onClick={() => window.print()}
        className="absolute end-3 top-3 z-10 size-8 rounded-md border bg-background hover:bg-accent"
      >
        <PrinterIcon className="size-4" />
      </TooltipIconButton>
      <Thread assistantName={assistantName} olderMessages={useThreadListOlderMessages()} />
    </div>
  );
}

/** The sidebar and the chat beside it. */
function Shell({ assistantName }: { assistantName: string | undefined }) {
  return (
    <div className="flex h-dvh w-full">
      <AgentCoreSidebar />
      <div className="relative min-w-0 flex-1 overflow-hidden">
        <ChatThread assistantName={assistantName} />
      </div>
    </div>
  );
}

/**
 * The chat: its providers, and the shell under them. Renders inside a `HubAuthProvider`; sign-in
 * is the Implementation's.
 */
export function ChatApp({ assistantName, endpoint }: ChatAppProps) {
  const [route] = useState(() => endpoint ?? pageEndpoint());
  const threads = useThreadListAdapter();

  // `useRemoteThreadListRuntime` calls this once per thread, so the runs name the open thread
  // rather than the tab. Built once, because it is read by identity.
  const [useThreadRuntime] = useState(
    () =>
      function useThreadRuntime() {
        return useAgUiThreadRuntime(route);
      },
  );

  // Every answer the host has given, by name. Built once: the cache is the app's, not a render's.
  // Nothing goes stale on a clock: an older page of a thread's history never changes once read.
  const [queryClient] = useState(
    () => new QueryClient({ defaultOptions: { queries: { staleTime: Infinity, retry: 1 } } }),
  );

  const runtime = useRemoteThreadListRuntime({
    runtimeHook: useThreadRuntime,
    adapter: threads,
  });

  return (
    <QueryClientProvider client={queryClient}>
      <AssistantRuntimeProvider runtime={runtime}>
        <TooltipProvider>
          <SidebarProvider>
            <Shell assistantName={assistantName} />
          </SidebarProvider>
        </TooltipProvider>
      </AssistantRuntimeProvider>
    </QueryClientProvider>
  );
}
