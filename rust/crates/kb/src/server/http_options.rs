use secrecy::SecretString;

/// What the HTTP side of the server needs besides the search.
#[derive(Debug, Clone, Default)]
pub struct HttpOptions {
    /// A caller must send this as a bearer token.
    pub token: Option<SecretString>,
    /// Host names the server answers to. Empty keeps the library's default of loopback names.
    pub allowed_hosts: Vec<String>,
}
