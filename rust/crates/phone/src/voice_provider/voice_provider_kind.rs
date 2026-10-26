use serde::Deserialize;

/// Which voice service answers the calls, the value of `OPENWEBUI_PHONE_VOICE_PROVIDER`.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Default, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum VoiceProviderKind {
    /// OpenAI's GPT-Live.
    #[default]
    Openai,
}
