use secrecy::SecretString;

/// What a program needs to sign in as a service account: the API key for REST calls, and the
/// password for the sign-in token the socket needs.
#[derive(Debug, Clone)]
pub struct ServiceLogin {
    pub api_key: SecretString,
    pub password: SecretString,
}
