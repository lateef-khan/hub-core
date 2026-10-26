/// The label and the rules in front of the summary. A call's topic is unknown, and a number can
/// be typed or spoofed by someone else, so the voice is told to ask before it uses any of it.
pub const LABEL: &str = "A staff note from this caller's earlier call, for context only. It may not be why they are calling: ask what the call is about. Do not repeat any detail from it until the caller confirms the call is about it.";

/// What every handoff note starts with, which a call finds the note by.
pub const HANDOFF_HEADING: &str = "Handoff";

/// The brief from a handoff note: the label, then the summary (everything after the heading
/// line). None when the note holds no summary.
pub fn brief_text(handoff_note: &str) -> Option<String> {
    let summary = handoff_note
        .split_once('\n')
        .map_or("", |(_, summary)| summary.trim());
    (!summary.is_empty()).then(|| format!("{LABEL}\n\n{summary}"))
}

#[cfg(test)]
mod tests {
    use super::{LABEL, brief_text};

    // The wording of the brief this program replaces, and the summary of a recorded handoff note.
    #[test]
    fn the_brief_is_the_label_then_the_summary() {
        let note = "Handoff — web chat\n\nAsked why the x80 belt slips after a week. Wants a technician visit.";

        assert_eq!(
            brief_text(note).as_deref(),
            Some(
                "A staff note from this caller's earlier call, for context only. It may not be why they are calling: ask what the call is about. Do not repeat any detail from it until the caller confirms the call is about it.\n\nAsked why the x80 belt slips after a week. Wants a technician visit."
            )
        );
        assert!(LABEL.starts_with("A staff note from this caller's earlier call"));
    }

    #[test]
    fn a_note_with_no_summary_gives_no_brief() {
        assert_eq!(brief_text("Handoff — web chat"), None);
        assert_eq!(brief_text("Handoff — phone, to sales\n\n   \n"), None);
    }
}
