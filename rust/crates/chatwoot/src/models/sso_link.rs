use serde::Deserialize;
use url::Url;

/// A one-time sign-in link for a user.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct SsoLink {
    pub url: Url,
}
