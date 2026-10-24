/// The cookie that holds the OAuth `state` between the redirect to ERPNext and the redirect
/// back.
pub(in crate::sign_in) const STATE_COOKIE: &str = "desk_oauth_state";

const PATH: &str = "/desk";
const LIFETIME_SECONDS: u32 = 600;

/// `Set-Cookie` text that stores `value`. `HttpOnly`, so a page script cannot read it; `Lax`,
/// so the browser still sends it on the redirect back from ERPNext.
pub(in crate::sign_in) fn set(value: &str, secure: bool) -> String {
    format!(
        "{STATE_COOKIE}={value}; Path={PATH}; Max-Age={LIFETIME_SECONDS}; HttpOnly; SameSite=Lax{}",
        if secure { "; Secure" } else { "" }
    )
}

/// `Set-Cookie` text that makes the browser drop the cookie.
pub(in crate::sign_in) fn clear(secure: bool) -> String {
    format!(
        "{STATE_COOKIE}=; Path={PATH}; Max-Age=0; HttpOnly; SameSite=Lax{}",
        if secure { "; Secure" } else { "" }
    )
}

/// The value of the cookie called `name` in a `Cookie` request header.
pub(in crate::sign_in) fn read<'a>(header: &'a str, name: &str) -> Option<&'a str> {
    header.split(';').find_map(|pair| {
        let (found, value) = pair.trim().split_once('=')?;
        (found == name).then_some(value)
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    // The attribute syntax is RFC 6265 section 4.1.
    #[test]
    fn set_writes_the_attributes_the_browser_needs() {
        assert_eq!(
            set("abc", false),
            "desk_oauth_state=abc; Path=/desk; Max-Age=600; HttpOnly; SameSite=Lax"
        );
        assert_eq!(
            set("abc", true),
            "desk_oauth_state=abc; Path=/desk; Max-Age=600; HttpOnly; SameSite=Lax; Secure"
        );
    }

    #[test]
    fn clear_expires_the_cookie_at_once() {
        assert_eq!(
            clear(false),
            "desk_oauth_state=; Path=/desk; Max-Age=0; HttpOnly; SameSite=Lax"
        );
    }

    #[test]
    fn read_finds_one_cookie_among_several() {
        let header = "theme=dark; desk_oauth_state=xyz; other=1";

        assert_eq!(read(header, "desk_oauth_state"), Some("xyz"));
        assert_eq!(read(header, "missing"), None);
    }
}
