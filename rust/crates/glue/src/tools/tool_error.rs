/// Why a tool could not run.
#[derive(Debug, thiserror::Error)]
pub enum ToolError {
    #[error("the chat is not a web chat")]
    NotAWebChat,
    #[error(transparent)]
    Chatwoot(#[from] chatwoot::Error),
    #[error(transparent)]
    OpenWebUi(#[from] open_webui::Error),
    #[error(transparent)]
    Json(#[from] serde_json::Error),
}
