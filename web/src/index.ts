import "./styles.css";

export {
  HubAuthProvider,
  HubVisitorProvider,
  NotSignedInError,
  useHubAuth,
} from "./auth/hub-auth-provider";
export { AuthGate, useSignedIn } from "./auth/auth-gate";
export { authFetch, signInUrl } from "./auth/api/auth-fetch";
export type { AuthGateProps } from "./auth/types/auth-gate-props.type";
export type { Me } from "./api/types.gen";
export type { HubAuth } from "./auth/types/hub-auth.type";
export type { HubAuthProviderProps } from "./auth/types/hub-auth-provider-props.type";
export type { HubCaller } from "./auth/types/hub-caller.type";
export type { HubTokenSource } from "./auth/types/hub-token-source.type";
export type { HubVisitorProviderProps } from "./auth/types/hub-visitor-provider-props.type";

export { ChatApp } from "./chat/chat-app";
export type { ChatAppProps } from "./chat/types/chat-app-props.type";
export { AgentCoreSidebar } from "./chat/components/agent-core-sidebar";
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
export { createAgentCoreThreadListAdapter } from "./threads/agent-core-thread-list-adapter";
export { useAgUiThreadRuntime } from "./threads/hooks/use-ag-ui-thread-runtime";
export { useThreadListOlderMessages } from "./threads/hooks/use-thread-list-older-messages";
export { createThreadsApi } from "./threads/api/threads-api";
export type { ThreadsApi } from "./threads/types/threads-api.type";
export { FeedbackProvider } from "./feedback/components/feedback-provider";
export { createFeedbackSink } from "./feedback/feedback-sink";
export type { FeedbackSink } from "./feedback/feedback-sink";
export { TypingReporter } from "./handoff/components/typing-reporter";
export { HostRefusedError } from "./shared/api-client";
export type { FetchLike } from "./shared/types/fetch-like.type";

export { WidgetApp } from "./widget/widget-app";
export type { WidgetAppProps } from "./widget/types/widget-app-props.type";
