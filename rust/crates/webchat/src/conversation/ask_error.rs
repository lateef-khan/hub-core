/// Why a question got no answer.
#[derive(Debug, thiserror::Error)]
pub enum AskError {
    #[error(transparent)]
    Chatwoot(#[from] chatwoot::Error),
    #[error(transparent)]
    OpenWebUi(#[from] open_webui::Error),
}
