use serde::Deserialize;

/// How much an agent's model reasons before it answers. Setup sends the word on in the form the
/// API of the base model's connection takes: `reasoning_effort` for chat completions and
/// `reasoning.effort` for responses.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Effort {
    Low,
    Medium,
    High,
}

impl Effort {
    pub fn as_str(self) -> &'static str {
        match self {
            Self::Low => "low",
            Self::Medium => "medium",
            Self::High => "high",
        }
    }
}
