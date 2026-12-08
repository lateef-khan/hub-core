/// An outside number with all but its last 4 digits hidden, such as `•••0142`. A hidden caller
/// (GoTo writes `Anonymous`), no number, or one too short to hide anything is `hidden`.
pub(crate) fn masked_number(number: Option<&str>) -> String {
    let digits: Vec<char> = number
        .filter(|number| number.starts_with('+'))
        .map(|number| number.chars().filter(char::is_ascii_digit).collect())
        .unwrap_or_default();
    if digits.len() <= 4 {
        return "hidden".into();
    }
    let last_four: String = digits[digits.len() - 4..].iter().collect();
    format!("•••{last_four}")
}

#[cfg(test)]
mod tests {
    use super::masked_number;

    #[test]
    fn only_the_last_four_digits_show() {
        assert_eq!(masked_number(Some("+12015550142")), "•••0142");
    }

    #[test]
    fn a_hidden_caller_a_missing_number_and_a_short_one_show_hidden() {
        assert_eq!(masked_number(Some("Anonymous")), "hidden");
        assert_eq!(masked_number(None), "hidden");
        assert_eq!(masked_number(Some("+1234")), "hidden");
    }
}
