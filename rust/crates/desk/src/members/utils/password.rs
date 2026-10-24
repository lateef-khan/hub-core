use std::fmt::Write;

/// A password nobody keeps: the person only ever signs in through a one-time link. It ends in
/// a lower and an upper case letter, a digit and a symbol, which Chatwoot's password rules ask
/// for.
pub(in crate::members) fn random_password() -> String {
    let mut bytes = [0u8; 32];
    getrandom::fill(&mut bytes).expect("the system has a source of randomness");
    let mut password = bytes.iter().fold(String::new(), |mut text, byte| {
        let _ = write!(text, "{byte:02x}");
        text
    });
    password.push_str("aA1!");
    password
}

#[cfg(test)]
mod tests {
    use super::random_password;

    #[test]
    fn it_has_every_kind_of_character_chatwoot_asks_for() {
        let password = random_password();

        assert!(password.len() >= 8);
        assert!(password.chars().any(|c| c.is_ascii_lowercase()));
        assert!(password.chars().any(|c| c.is_ascii_uppercase()));
        assert!(password.chars().any(|c| c.is_ascii_digit()));
        assert!(password.chars().any(|c| !c.is_ascii_alphanumeric()));
    }

    #[test]
    fn two_passwords_differ() {
        assert_ne!(random_password(), random_password());
    }
}
