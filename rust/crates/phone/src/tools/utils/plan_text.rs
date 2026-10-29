use crate::tools::ToolError;

/// One append to the voice holds at most 500 tokens, and the voice refuses a longer one without
/// anyone noticing. This many characters stays under that.
pub const PLAN_LIMIT: usize = 1000;

/// The plan's text, if it is there and short enough to send.
pub fn plan_text(text: Option<&str>) -> Result<&str, ToolError> {
    let text = text.ok_or(ToolError::MissingArgument("the plan text"))?;
    let length = text.chars().count();
    if length > PLAN_LIMIT {
        return Err(ToolError::PlanTooLong(length));
    }
    Ok(text)
}

#[cfg(test)]
mod tests {
    use super::plan_text;

    #[test]
    fn a_plan_of_1000_characters_is_sent() {
        let text = "é".repeat(1000);

        assert_eq!(plan_text(Some(&text)).ok(), Some(text.as_str()));
    }

    #[test]
    fn a_plan_over_1000_characters_is_refused() {
        let text = "a".repeat(1001);

        assert_eq!(
            plan_text(Some(&text)).unwrap_err().to_string(),
            "the plan has 1001 characters; a plan holds at most 1000, so send a shorter one"
        );
    }

    #[test]
    fn a_missing_plan_is_refused() {
        assert_eq!(
            plan_text(None).unwrap_err().to_string(),
            "the plan text is missing"
        );
    }
}
