/// Why a tool could not run.
#[derive(Debug, thiserror::Error)]
pub enum ToolError {
    #[error("the chat is not the chat of a Chatwoot conversation")]
    NotAChatwootChat,
    #[error(transparent)]
    Chatwoot(#[from] chatwoot::Error),
    #[error(transparent)]
    OpenWebUi(#[from] open_webui::Error),
}
