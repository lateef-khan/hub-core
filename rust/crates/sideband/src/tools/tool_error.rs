/// Why a tool could not run. The model reads the text, so it says what went wrong.
#[derive(Debug, thiserror::Error)]
pub enum ToolError {
    #[error("the call has ended")]
    CallEnded,
    #[error("this chat is not a call")]
    NotACall,
    #[error("{0} is missing")]
    MissingArgument(&'static str),
    #[error(transparent)]
    OpenWebUi(#[from] open_webui::Error),
    #[error(transparent)]
    Chatwoot(#[from] chatwoot::Error),
    #[error(transparent)]
    Json(#[from] serde_json::Error),
}
