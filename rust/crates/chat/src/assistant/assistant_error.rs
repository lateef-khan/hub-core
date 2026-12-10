/// Why an assistant gave no answer.
#[derive(Debug, thiserror::Error)]
pub enum AssistantError {
    #[error(transparent)]
    OpenWebUi(#[from] open_webui::Error),
    #[error(transparent)]
    Agno(#[from] agno::Error),
    /// An inbox names an Agno agent, and the program has no Agno client.
    #[error("Agno is not set up: OPENWEBUI_HUB_AGNO_URL and OPENWEBUI_HUB_AGNO_KEY")]
    NoAgno,
    /// The Agno session is not one this program opened, or it was closed.
    #[error("no such Agno session")]
    NoSession,
}
