use secrecy::SecretString;

/// What the HTTP side of an MCP server needs besides the server itself.
#[derive(Debug, Clone, Default)]
pub struct HttpOptions {
    /// When set, a caller must send this as a bearer token.
    pub token: Option<SecretString>,
    /// Host names the server answers to. Empty keeps the library's default of loopback names.
    pub allowed_hosts: Vec<String>,
}
