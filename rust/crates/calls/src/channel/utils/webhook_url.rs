use url::Url;

/// The address GoTo posts events to: `{public_url}/goto/webhook/{secret}`. A path already on
/// the public address stays in front.
pub fn webhook_url(public_url: &Url, secret: &str) -> Url {
    let mut url = public_url.clone();
    url.set_query(None);
    url.set_fragment(None);
    url.path_segments_mut()
        .expect("an http address can hold a path")
        .pop_if_empty()
        .extend(["goto", "webhook", secret]);
    url
}

#[cfg(test)]
mod tests {
    use url::Url;

    use super::webhook_url;

    fn url(text: &str) -> Url {
        text.parse().unwrap()
    }

    #[test]
    fn the_secret_goes_at_the_end_of_the_webhook_path() {
        assert_eq!(
            webhook_url(&url("https://hub.example.test"), "probe").as_str(),
            "https://hub.example.test/goto/webhook/probe"
        );
    }

    #[test]
    fn a_trailing_slash_on_the_public_address_is_not_doubled() {
        assert_eq!(
            webhook_url(&url("https://hub.example.test/"), "probe").as_str(),
            "https://hub.example.test/goto/webhook/probe"
        );
    }

    #[test]
    fn a_path_on_the_public_address_stays_in_front() {
        assert_eq!(
            webhook_url(&url("https://hub.example.test/calls"), "probe").as_str(),
            "https://hub.example.test/calls/goto/webhook/probe"
        );
    }

    #[test]
    fn a_secret_with_a_space_or_a_slash_is_escaped() {
        assert_eq!(
            webhook_url(&url("https://hub.example.test"), "a b/c").as_str(),
            "https://hub.example.test/goto/webhook/a%20b%2Fc"
        );
    }
}
