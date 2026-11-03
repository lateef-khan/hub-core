/// The host a call is referred to: the one the phone file names, else the one the bridge put in
/// the call's `From` address. A blank setting counts as not set.
pub fn bridge_host(configured: Option<&str>, from: Option<String>) -> Option<String> {
    configured
        .map(str::trim)
        .filter(|host| !host.is_empty())
        .map(str::to_owned)
        .or(from)
}

#[cfg(test)]
mod tests {
    use super::bridge_host;

    #[test]
    fn the_phone_file_wins_over_the_from_address() {
        assert_eq!(
            bridge_host(Some(" pbx.example "), Some("atlanta.example.com".into())).as_deref(),
            Some("pbx.example")
        );
    }

    #[test]
    fn a_blank_or_missing_setting_takes_the_from_host() {
        for configured in [None, Some(""), Some("  ")] {
            assert_eq!(
                bridge_host(configured, Some("atlanta.example.com".into())).as_deref(),
                Some("atlanta.example.com")
            );
        }
        assert_eq!(bridge_host(Some(""), None), None);
    }
}
