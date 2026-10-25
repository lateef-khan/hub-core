/// The caller's number as Chatwoot takes it (E.164). An internal extension, a hidden number or
/// anything else that is not a phone number becomes `fallback`.
pub fn caller_number(from: Option<&str>, fallback: &str) -> String {
    let from = from.unwrap_or_default().trim();
    let digits: String = from.chars().filter(char::is_ascii_digit).collect();
    if from.starts_with('+') && (8..=15).contains(&digits.len()) {
        return format!("+{digits}");
    }
    match digits.len() {
        10 => format!("+1{digits}"),
        11 if digits.starts_with('1') => format!("+{digits}"),
        _ => fallback.to_owned(),
    }
}

#[cfg(test)]
mod tests {
    use super::caller_number;

    const FALLBACK: &str = "+12015550100";

    #[test]
    fn an_international_number_is_kept() {
        assert_eq!(
            caller_number(Some("+12015550142"), FALLBACK),
            "+12015550142"
        );
        assert_eq!(
            caller_number(Some("+44 20 7946 0958"), FALLBACK),
            "+442079460958"
        );
    }

    #[test]
    fn a_ten_digit_number_is_a_north_american_one() {
        assert_eq!(
            caller_number(Some("(201) 555-0142"), FALLBACK),
            "+12015550142"
        );
        assert_eq!(caller_number(Some("12015550142"), FALLBACK), "+12015550142");
    }

    #[test]
    fn an_extension_or_a_missing_number_uses_the_fallback() {
        assert_eq!(caller_number(Some("1101"), FALLBACK), FALLBACK);
        assert_eq!(caller_number(Some("anonymous"), FALLBACK), FALLBACK);
        assert_eq!(caller_number(None, FALLBACK), FALLBACK);
        // 7 digits after the plus is one short of an international number.
        assert_eq!(caller_number(Some("+1234567"), FALLBACK), FALLBACK);
    }
}
