/// Why a tool could not run.
#[derive(Debug, thiserror::Error)]
pub enum ToolError {
    #[error("the session is not the session of a Chatwoot conversation")]
    NotAChatwootChat,
    #[error(transparent)]
    Chatwoot(#[from] chatwoot::Error),
    #[error(transparent)]
    Assistant(#[from] crate::assistant::AssistantError),
}
