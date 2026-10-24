/// The digits GoTo dials for a transfer target: `tel:1101` and `sip:1101@pbx` both give `1101`.
/// Only digits, `*` and `#` are kept; `None` when the target holds none.
pub fn dial_string(target: &str) -> Option<String> {
    let rest = target.split_once(':').map_or(target, |(_, rest)| rest);
    let user = rest.trim_start_matches("//").split('@').next()?;
    // `;user=phone` and other SIP parameters follow the number.
    let number = user.split(';').next()?;
    let digits: String = number
        .chars()
        .filter(|c| c.is_ascii_digit() || matches!(c, '*' | '#'))
        .collect();
    (!digits.is_empty()).then_some(digits)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn dial_string_reads_tel_and_sip() {
        assert_eq!(dial_string("tel:1101").as_deref(), Some("1101"));
        assert_eq!(dial_string("sip:1101@pbx").as_deref(), Some("1101"));
        assert_eq!(dial_string("tel:"), None);
    }

    #[test]
    fn dial_string_keeps_only_dialable_characters() {
        assert_eq!(
            dial_string("tel:+1-202-555-0100").as_deref(),
            Some("12025550100")
        );
        assert_eq!(
            dial_string("sips:1101@pbx.example;user=phone").as_deref(),
            Some("1101")
        );
        assert_eq!(dial_string("sip:desk@pbx.example"), None);
    }
}
