use url::Url;

/// Where GoTo's hosts are. [`Endpoints::default`] is GoTo itself; a test points all four at a
/// stand-in server.
#[derive(Debug, Clone)]
pub struct Endpoints {
    /// The full URL of the token swap.
    pub token: Url,
    /// Channels, subscriptions, call reports, voice admin and account users.
    pub api: Url,
    /// The Admin API, which lists the sign-in email of each user.
    pub admin: Url,
    /// The web-calls API, which drives the calls of a GoTo web device.
    pub web_calls: Url,
}

impl Default for Endpoints {
    fn default() -> Self {
        let parse = |url: &str| Url::parse(url).expect("a built-in URL is valid");
        Self {
            token: parse("https://authentication.logmeininc.com/oauth/token"),
            api: parse("https://api.goto.com/"),
            admin: parse("https://api.getgo.com/"),
            web_calls: parse("https://webrtc.jive.com/"),
        }
    }
}
