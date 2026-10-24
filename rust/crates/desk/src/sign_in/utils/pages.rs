/// A plain page with one line, for a browser that cannot be helped any other way.
pub(in crate::sign_in) fn plain(title: &str, text: &str) -> String {
    format!("<!doctype html><meta charset=\"utf-8\"><title>{title}</title><p>{text}</p>")
}

#[cfg(test)]
mod tests {
    use super::plain;

    #[test]
    fn the_page_holds_the_title_and_the_line() {
        assert_eq!(
            plain("Could not sign in", "Reload in a minute."),
            "<!doctype html><meta charset=\"utf-8\"><title>Could not sign in</title><p>Reload in a minute.</p>"
        );
    }
}
