/// The SIP URI a call is referred to: the extension is the user part, and `host` is the phone
/// bridge. Asterisk answers 400 to a `Refer-To` that is not a `sip:` or `sips:` URI.
pub fn refer_uri(extension: &str, host: &str) -> String {
    // RFC 3261 section 19.1.1: `#` is not allowed in the user part of a SIP URI.
    let user = extension.replace('#', "%23");

    format!("sip:{user}@{host}")
}

#[cfg(test)]
mod tests {
    use super::refer_uri;

    // RFC 3261 section 19.1.1: `sip:alice@atlanta.com` is a SIP URI.
    #[test]
    fn an_extension_and_a_host_make_a_sip_uri() {
        assert_eq!(refer_uri("1101", "atlanta.com"), "sip:1101@atlanta.com");
        assert_eq!(
            refer_uri("1101", "pc33.atlanta.com:5060"),
            "sip:1101@pc33.atlanta.com:5060"
        );
    }

    #[test]
    fn a_star_stays_and_a_hash_is_escaped() {
        assert_eq!(refer_uri("*97", "atlanta.com"), "sip:*97@atlanta.com");
        assert_eq!(refer_uri("12#", "atlanta.com"), "sip:12%23@atlanta.com");
    }
}
