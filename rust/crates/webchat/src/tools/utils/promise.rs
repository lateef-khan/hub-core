use chatwoot::models::OfficeHours;

/// What the visitor is told after the hand-off: a person replies here, and when, if the office
/// is closed. `office` is none when the hours could not be read, and then nothing is said about
/// them.
pub fn promise(conversation: u64, office: Option<&OfficeHours>) -> String {
    let reply = "A person from our team will reply here in this chat";
    match office.filter(|office| !office.open) {
        Some(closed) => format!(
            "The office is closed now. {reply} when it opens, {}. Your code is {conversation}.",
            closed
                .next_opening
                .as_deref()
                .unwrap_or("on the next working day")
        ),
        None => format!("{reply}. Your code is {conversation}."),
    }
}

#[cfg(test)]
mod tests {
    use chatwoot::models::OfficeHours;

    use super::promise;

    fn hours(open: bool, next_opening: Option<&str>) -> OfficeHours {
        OfficeHours {
            open,
            time_zone: "America/Chicago".into(),
            now: "Saturday 10:00".into(),
            today: "closed".into(),
            next_opening: next_opening.map(str::to_owned),
            opens_in_minutes: None,
        }
    }

    // The wording is Hub Core's RequestHumanTool.
    #[test]
    fn open_office_promises_a_reply_here() {
        assert_eq!(
            promise(18, Some(&hours(true, None))),
            "A person from our team will reply here in this chat. Your code is 18."
        );
    }

    #[test]
    fn closed_office_says_when_it_opens() {
        assert_eq!(
            promise(18, Some(&hours(false, Some("Friday 2026-09-25 09:00")))),
            "The office is closed now. A person from our team will reply here in this chat when it opens, Friday 2026-09-25 09:00. Your code is 18."
        );
    }

    #[test]
    fn closed_office_with_no_next_opening_says_the_next_working_day() {
        assert!(
            promise(18, Some(&hours(false, None)))
                .contains("when it opens, on the next working day. Your code")
        );
    }

    #[test]
    fn unreadable_hours_are_left_out() {
        assert_eq!(
            promise(18, None),
            "A person from our team will reply here in this chat. Your code is 18."
        );
    }
}
