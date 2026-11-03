use std::sync::LazyLock;

use regex::Regex;

use crate::tools::PLAN_LIMIT;

/// A line that opens with `PLAN:`, in any letter case and with the markdown a model puts around
/// a label (`**Plan:**`, `> plan:`, `- PLAN:`).
static PLAN_LINE: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r"(?im)^[\s>*_#-]*plan[\s*_]*:[\s*_]*").expect("the plan line pattern is valid")
});

/// Splits the model's reply into what the voice reads and the plan. The model ends its reply with
/// a plan line, `PLAN: ...`, or leaves it out. The last such line and everything after it are the
/// plan; the rest is the answer. A plan longer than the voice takes is cut to fit.
pub fn split_plan(reply: &str) -> (String, Option<String>) {
    let Some(label) = PLAN_LINE.find_iter(reply).last() else {
        return (reply.trim().to_owned(), None);
    };
    let answer = reply[..label.start()].trim().to_owned();
    let plan = reply[label.end()..].trim();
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
    fn the_label_may_come_in_any_case_or_with_markdown() {
        for label in [
            "Plan:",
            "plan:",
            "**PLAN:**",
            "- PLAN:",
            "> Plan :",
            "__Plan:__",
        ] {
            assert_eq!(
                split(&format!("Done.\n{label} Ask which year.")),
                ("Done.".to_owned(), Some("Ask which year.".to_owned())),
                "{label}"
            );
        }
    }

    #[test]
    fn a_plan_over_several_lines_is_all_cut_off_the_answer() {
        assert_eq!(
            split("Done.\nPLAN: Ask which year.\nThen look up the part."),
            (
                "Done.".to_owned(),
                Some("Ask which year.\nThen look up the part.".to_owned())
            )
        );
    }

    #[test]
    fn only_the_last_plan_line_counts() {
        assert_eq!(
            split("Plan: old\nDone.\nPLAN: new"),
            ("Plan: old\nDone.".to_owned(), Some("new".to_owned()))
        );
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
