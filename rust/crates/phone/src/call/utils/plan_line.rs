use crate::tools::PLAN_LIMIT;

/// The plain label that opens the plan line.
const LABEL: &str = "PLAN:";

/// Splits the model's reply into what the voice reads and the plan. The model ends its reply with
/// one plan line, `PLAN: ...`, or leaves it out. Only the reply's last non-empty line counts, and
/// only with that exact label; a plan longer than the voice takes is cut to fit.
pub fn split_plan(reply: &str) -> (String, Option<String>) {
    let reply = reply.trim_end();
    let start = reply.rfind('\n').map_or(0, |at| at + 1);
    let Some(plan) = reply[start..].trim_start().strip_prefix(LABEL) else {
        return (reply.trim().to_owned(), None);
    };

    let answer = reply[..start].trim().to_owned();
    let plan = plan.trim();
    if plan.is_empty() {
        return (answer, None);
    }

    (answer, Some(plan.chars().take(PLAN_LIMIT).collect()))
}

#[cfg(test)]
mod tests {
    use super::split_plan;

    fn split(reply: &str) -> (String, Option<String>) {
        split_plan(reply)
    }

    #[test]
    fn the_last_line_is_the_plan_and_the_rest_is_the_answer() {
        assert_eq!(
            split("Your console shows E3.\nPLAN: Ask for the model number, then look up the part."),
            (
                "Your console shows E3.".to_owned(),
                Some("Ask for the model number, then look up the part.".to_owned())
            )
        );
    }

    #[test]
    fn a_reply_with_no_plan_line_is_all_answer() {
        assert_eq!(
            split("  It is in stock.  "),
            ("It is in stock.".to_owned(), None)
        );
        assert_eq!(split(""), (String::new(), None));
    }

    #[test]
    fn a_plan_label_on_any_line_but_the_last_is_speech() {
        let reply = "We sell two plans.\nPlan: Extended, 3 years\nPlan: Basic, 1 year\nWhich one suits you?";
        assert_eq!(split(reply), (reply.to_owned(), None));
        assert_eq!(
            split("PLAN: old\nDone."),
            ("PLAN: old\nDone.".to_owned(), None)
        );
    }

    #[test]
    fn only_the_plain_capital_label_is_a_plan() {
        for line in [
            "Plan: Ask which year.",
            "plan: Ask which year.",
            "**PLAN:** Ask which year.",
            "- PLAN: Ask which year.",
        ] {
            let reply = format!("Done.\n{line}");
            assert_eq!(split(&reply), (reply.clone(), None), "{line}");
        }
    }

    #[test]
    fn the_word_plan_inside_a_sentence_is_speech() {
        assert_eq!(
            split("The service plan: it covers parts."),
            ("The service plan: it covers parts.".to_owned(), None)
        );
        assert_eq!(
            split("We plan to ship it today."),
            ("We plan to ship it today.".to_owned(), None)
        );
    }

    #[test]
    fn blank_lines_after_the_plan_line_do_not_hide_it() {
        assert_eq!(
            split("Done.\nPLAN: Ask which year.\n\n  "),
            ("Done.".to_owned(), Some("Ask which year.".to_owned()))
        );
    }

    #[test]
    fn an_empty_plan_line_is_dropped_from_the_answer() {
        assert_eq!(split("Done.\nPLAN:"), ("Done.".to_owned(), None));
    }

    #[test]
    fn a_plan_longer_than_the_voice_takes_is_cut() {
        let (answer, plan) = split(&format!("Done.\nPLAN: {}", "é".repeat(1200)));

        assert_eq!(answer, "Done.");
        assert_eq!(plan.unwrap().chars().count(), 1000);
    }

    #[test]
    fn a_reply_of_only_a_plan_has_no_answer() {
        assert_eq!(
            split("PLAN: Ask which year."),
            (String::new(), Some("Ask which year.".to_owned()))
        );
    }
}
