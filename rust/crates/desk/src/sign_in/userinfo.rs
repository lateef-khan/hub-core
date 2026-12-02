use serde::Deserialize;
use url::Url;

/// What the ERP says about the person who just signed in.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct Userinfo {
    pub email: Option<String>,
    pub name: Option<String>,
    #[serde(default)]
    pub roles: Vec<String>,
}

impl Userinfo {
    /// Reads the ERP's `openid_profile` with the person's access token.
    pub async fn fetch(
        http: &reqwest::Client,
        url: Url,
        access_token: &str,
    ) -> Result<Self, reqwest::Error> {
        http.get(url)
            .bearer_auth(access_token)
            .send()
            .await?
            .error_for_status()?
            .json()
            .await
    }
}
