use phonenumber::Mode;

/// A number as staff read it, such as `+1 201-555-0100`. A number that cannot be read, such as
/// a hidden caller's `Anonymous`, comes back as it is.
pub fn display_phone(e164: &str) -> String {
    phonenumber::parse(None, e164)
        .map(|number| number.format().mode(Mode::International).to_string())
        .unwrap_or_else(|_| e164.to_owned())
}

#[cfg(test)]
mod tests {
    use super::display_phone;

    #[test]
    fn a_us_number_is_shown_with_its_dashes() {
        assert_eq!(display_phone("+12015550100"), "+1 201-555-0100");
    }

    #[test]
    fn a_number_of_another_country_follows_its_own_layout() {
        assert_eq!(display_phone("+442079460123"), "+44 20 7946 0123");
    }

    #[test]
    fn a_number_that_cannot_be_read_is_shown_as_it_is() {
        assert_eq!(display_phone("Anonymous"), "Anonymous");
    }
}
