use sha2::{Digest, Sha256};
use subtle::ConstantTimeEq;

/// Whether the secret in the path is the one that was set. Hashes are compared, so the check
/// takes the same time whatever the given secret's length or its first wrong character. With no
/// secret set nothing matches.
pub fn secret_matches(given: &str, expected: Option<&str>) -> bool {
    match expected {
        Some(expected) if !expected.is_empty() => Sha256::digest(given)
            .ct_eq(&Sha256::digest(expected))
            .into(),
        _ => false,
    }
}

#[cfg(test)]
mod tests {
    use super::secret_matches;

    #[test]
    fn only_the_set_secret_matches() {
        assert!(secret_matches("probe", Some("probe")));
        assert!(!secret_matches("guess", Some("probe")));
        assert!(!secret_matches("prob", Some("probe")));
    }

    #[test]
    fn with_no_secret_set_nothing_matches() {
        assert!(!secret_matches("", Some("")));
        assert!(!secret_matches("probe", Some("")));
        assert!(!secret_matches("probe", None));
    }
}
