use std::fmt;

use serde::Deserialize;

/// How a setting names an agent of the Hub's AgentOS: `agno:<agent>`.
const AGNO_PREFIX: &str = "agno:";

/// Who answers a chat inbox or a phone line: an Open WebUI model, or an agent of the Hub's
/// AgentOS. A setting names the model's id, or `agno:<agent>` for the agent, so every setting
/// that does not say `agno:` stays on Open WebUI.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(try_from = "String")]
pub enum Answerer {
    OpenWebUi { model: String },
    Agno { agent: String },
}

impl Answerer {
    /// # Errors
    ///
    /// The reason, when `value` is blank or is `agno:` with no agent.
    pub fn parse(value: &str) -> Result<Self, String> {
        let value = value.trim();
        if let Some(agent) = value.strip_prefix(AGNO_PREFIX) {
            let agent = agent.trim();
            if agent.is_empty() {
                return Err(format!(
                    "`{value}` names no agent: write {AGNO_PREFIX}<agent>"
                ));
            }
            return Ok(Self::Agno {
                agent: agent.to_owned(),
            });
        }
        if value.is_empty() {
            return Err("it names no model".to_owned());
        }
        Ok(Self::OpenWebUi {
            model: value.to_owned(),
        })
    }

    pub fn is_agno(&self) -> bool {
        matches!(self, Self::Agno { .. })
    }
}

impl TryFrom<String> for Answerer {
    type Error = String;

    fn try_from(value: String) -> Result<Self, Self::Error> {
        Self::parse(&value)
    }
}

impl fmt::Display for Answerer {
    fn fmt(&self, formatter: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::OpenWebUi { model } => write!(formatter, "the Open WebUI model {model}"),
            Self::Agno { agent } => write!(formatter, "the Agno agent {agent}"),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::Answerer;

    #[test]
    fn a_model_id_is_open_webui_and_agno_names_an_agent() {
        assert_eq!(
            Answerer::parse("guest"),
            Ok(Answerer::OpenWebUi {
                model: "guest".to_owned()
            })
        );
        assert_eq!(
            Answerer::parse("qwen3:8b"),
            Ok(Answerer::OpenWebUi {
                model: "qwen3:8b".to_owned()
            })
        );
        assert_eq!(
            Answerer::parse("agno:helper"),
            Ok(Answerer::Agno {
                agent: "helper".to_owned()
            })
        );
    }

    #[test]
    fn agno_with_no_agent_and_a_blank_value_are_refused() {
        assert!(
            Answerer::parse("agno:")
                .unwrap_err()
                .contains("agno:<agent>")
        );
        assert!(Answerer::parse("  ").is_err());
    }
}
