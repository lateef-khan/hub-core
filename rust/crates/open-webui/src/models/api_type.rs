/// Which of the provider's APIs an AI connection of Open WebUI talks to.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Default)]
pub enum ApiType {
    /// `/chat/completions`, the default.
    #[default]
    ChatCompletions,
    /// `/responses`.
    Responses,
}
