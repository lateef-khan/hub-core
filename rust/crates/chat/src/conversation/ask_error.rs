use crate::assistant::AssistantError;

/// Why a question got no answer.
#[derive(Debug, thiserror::Error)]
pub enum AskError {
    #[error(transparent)]
    Chatwoot(#[from] chatwoot::Error),
    #[error(transparent)]
    Assistant(#[from] AssistantError),
}
