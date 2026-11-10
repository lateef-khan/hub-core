/// The id of the hidden copy of the agent `agent_id` that runs on `base_model`.
///
/// Setup makes the copy and the phone asks it, and neither knows the other, so both build the id
/// here. It is the agent's id, `-fallback-`, and the base model's id in lower case with every
/// character Open WebUI may not take in an id (anything but a letter, digit, `.`, `_` or `-`)
/// turned into `-`.
pub fn fallback_agent_id(agent_id: &str, base_model: &str) -> String {
    let slug: String = base_model
        .trim()
        .chars()
        .map(|c| {
            let c = c.to_ascii_lowercase();
            if c.is_ascii_alphanumeric() || matches!(c, '.' | '_' | '-') {
                c
            } else {
                '-'
            }
        })
        .collect();

    format!("{}{slug}", fallback_agent_prefix(agent_id))
}

/// What every hidden copy of the agent `agent_id` has in front of its id.
pub fn fallback_agent_prefix(agent_id: &str) -> String {
    format!("{agent_id}-fallback-")
}

#[cfg(test)]
mod tests {
    use super::{fallback_agent_id, fallback_agent_prefix};

    #[test]
    fn the_copy_is_named_from_the_agent_and_the_model() {
        assert_eq!(
            fallback_agent_id("phone", "muse-spark-1.3-contributor"),
            "phone-fallback-muse-spark-1.3-contributor"
        );
    }

    #[test]
    fn a_character_an_id_may_not_have_becomes_a_dash() {
        assert_eq!(
            fallback_agent_id("phone", " OpenAI/GPT-5:free "),
            "phone-fallback-openai-gpt-5-free"
        );
    }

    #[test]
    fn every_copy_of_an_agent_starts_with_its_prefix() {
        assert!(fallback_agent_id("phone", "m").starts_with(&fallback_agent_prefix("phone")));
        assert_eq!(fallback_agent_prefix("phone"), "phone-fallback-");
    }
}
