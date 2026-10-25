use base64::Engine;
use base64::engine::general_purpose::STANDARD;
use secrecy::{ExposeSecret, SecretString};

/// The value of an `Authorization` header for HTTP basic sign-in (RFC 7617).
pub(in crate::telemetry) fn header_value(user: &str, password: &SecretString) -> SecretString {
    let credentials = format!("{user}:{}", password.expose_secret());
    SecretString::from(format!("Basic {}", STANDARD.encode(credentials)))
}

#[cfg(test)]
mod tests {
    use super::*;

    // The example in RFC 7617, section 2.
    #[test]
    fn the_header_is_basic_and_the_base64_of_user_colon_password() {
        let header = header_value("Aladdin", &SecretString::from("open sesame"));

        assert_eq!(header.expose_secret(), "Basic QWxhZGRpbjpvcGVuIHNlc2FtZQ==");
    }
}
