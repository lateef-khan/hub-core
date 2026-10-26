/// The agent's prompt, then the text of each pinned part after a blank line, in the order given.
/// With no part the prompt is returned as it is.
pub(crate) fn system_prompt(prompt: &str, parts: &[&str]) -> String {
    if parts.is_empty() {
        return prompt.to_owned();
    }
    let mut text = prompt.trim_end().to_owned();
    for part in parts {
        text.push_str("\n\n");
        text.push_str(part);
    }
    text.push('\n');
    text
}

#[cfg(test)]
mod tests {
    use super::system_prompt;

    #[test]
    fn an_agent_with_no_part_keeps_its_prompt_as_it_is() {
        assert_eq!(
            system_prompt("You are the guest.\n", &[]),
            "You are the guest.\n"
        );
    }

    #[test]
    fn the_parts_follow_the_prompt_in_the_order_listed_each_after_a_blank_line() {
        let text = system_prompt(
            "You are the guest.\n",
            &["## Tone\nBe kind.", "## Facts\nBe exact."],
        );

        assert_eq!(
            text,
            "You are the guest.\n\n## Tone\nBe kind.\n\n## Facts\nBe exact.\n"
        );
    }
}
