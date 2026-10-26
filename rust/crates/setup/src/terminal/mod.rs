//! The Hub terminal (Open Terminal), as Open WebUI reaches it.

use secrecy::SecretString;

/// Where Open WebUI connects to the Hub terminal, and the key it signs in with.
#[derive(Debug, Clone)]
pub struct Terminal {
    pub url: String,
    pub key: SecretString,
}

impl Terminal {
    /// The terminal's address on the network between Open WebUI and the terminal
    /// (hub/open-webui/compose.yaml, service `open-terminal`).
    pub const DEFAULT_URL: &'static str = "http://open-terminal:8000";
}
