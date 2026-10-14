import "./styles.css";

export {
  HubAuthProvider,
  HubVisitorProvider,
  NotSignedInError,
  useHubAuth,
} from "./auth/HubAuthProvider";
export type {
  HubAuth,
  HubAuthProviderProps,
  HubCaller,
  HubTokenSource,
  HubVisitorProviderProps,
} from "./auth/HubAuthProvider";

export { ChatApp } from "./features/chat/ChatApp";
export type { ChatAppProps } from "./features/chat/ChatApp";
export { AgentCoreSidebar } from "./features/chat/AgentCoreSidebar";
export { Thread } from "./components/assistant-ui/thread";
export type { ThreadComponents, ThreadProps } from "./components/assistant-ui/thread";
export {
  ThreadList,
  ThreadListItem,
  ThreadListItems,
  ThreadListNew,
  ThreadListRoot,
  ThreadListSearch,
} from "./components/assistant-ui/thread-list";
export { createAgentCoreThreadListAdapter } from "./features/threads/AgentCoreThreadListAdapter";
export { useAgUiThreadRuntime } from "./features/threads/AgUiThreadRuntime";
export { useThreadListOlderMessages } from "./features/threads/useThreadListOlderMessages";
export { createThreadsApi } from "./features/threads/api/threadsApi";
export type { ThreadsApi } from "./features/threads/api/threadsApi";
export { TypingReporter } from "./features/handoff/TypingReporter";
export { HostRefusedError } from "./lib/apiClient";
export type { FetchLike } from "./lib/apiClient";

export { WidgetApp } from "./widget/WidgetApp";
export type { WidgetAppProps } from "./widget/WidgetApp";

export { LauncherApp } from "./launcher/LauncherApp";
export type { LauncherAppProps } from "./launcher/LauncherApp";
export { isHubAppId } from "./launcher/hubMessages";
export type { HubAppId } from "./launcher/hubMessages";
