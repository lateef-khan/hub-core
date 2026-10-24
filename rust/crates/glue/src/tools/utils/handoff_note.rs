/// The private note staff read first: where the hand-off came from, then the model's summary.
pub fn handoff_note(summary: &str) -> String {
    let summary = summary.trim();
    if summary.is_empty() {
        "Handoff — web chat".to_owned()
    } else {
        format!("Handoff — web chat\n\n{summary}")
    }
}

#[cfg(test)]
mod tests {
    use super::handoff_note;

    #[test]
    fn the_summary_follows_the_heading() {
        assert_eq!(
            handoff_note("What they want\n- A technician visit\n"),
            "Handoff — web chat\n\nWhat they want\n- A technician visit"
        );
    }

    #[test]
    fn no_summary_leaves_the_heading_alone() {
        assert_eq!(handoff_note("  "), "Handoff — web chat");
    }
}
