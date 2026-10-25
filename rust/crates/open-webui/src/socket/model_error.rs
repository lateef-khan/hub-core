use serde::Deserialize;
use serde::de::IgnoredAny;

/// Open WebUI sends a model's error as text or as `{content: text}`.
#[derive(Debug, Clone, PartialEq, Deserialize)]
#[serde(untagged)]
pub(crate) enum ModelError {
    Text(String),
    Detail { content: Option<String> },
    Other(IgnoredAny),
}

impl ModelError {
    pub(crate) fn message(&self) -> String {
        match self {
            Self::Text(text)
            | Self::Detail {
                content: Some(text),
            } => text.clone(),
            Self::Detail { content: None } | Self::Other(_) => {
                "Open WebUI gave no reason".to_owned()
            }
        }
    }
}
