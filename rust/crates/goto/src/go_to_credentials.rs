use secrecy::SecretString;

/// The keys that sign the client in, and the account its calls are about.
#[derive(Debug, Clone)]
pub struct GoToCredentials {
    /// The OAuth client's id. The client needs the Personal Access Token grant.
    pub client_id: String,
    pub client_secret: SecretString,
    /// The Personal Access Token, swapped for a one-hour access token.
    pub pat: SecretString,
    /// The GoTo account. Calls about the account fail without it; web calls do not need it.
    pub account_key: Option<String>,
}
