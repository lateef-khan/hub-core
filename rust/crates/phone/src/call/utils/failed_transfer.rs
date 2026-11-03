/// What the voice says when the phone side did not put the caller through. It asks the caller to
/// call back in office hours only when the office is closed: said during office hours it sends the
/// caller away for nothing. `open` is None when the hours could not be read.
pub fn failed_transfer_line(open: Option<bool>) -> &'static str {
    if open == Some(false) {
        "Sorry, I couldn't reach the team just now. Please call back during office hours. Goodbye."
    } else {
        "Sorry, I couldn't reach the team just now. Goodbye."
    }
}

#[cfg(test)]
mod tests {
    use super::failed_transfer_line;

    #[test]
    fn an_open_office_is_not_told_to_call_back_in_office_hours() {
        assert_eq!(
            failed_transfer_line(Some(true)),
            "Sorry, I couldn't reach the team just now. Goodbye."
        );
    }

    #[test]
    fn a_closed_office_is_told_to_call_back_in_office_hours() {
        assert_eq!(
            failed_transfer_line(Some(false)),
            "Sorry, I couldn't reach the team just now. Please call back during office hours. Goodbye."
        );
    }

    #[test]
    fn hours_that_cannot_be_read_say_nothing_about_office_hours() {
        assert_eq!(
            failed_transfer_line(None),
            "Sorry, I couldn't reach the team just now. Goodbye."
        );
    }
}
