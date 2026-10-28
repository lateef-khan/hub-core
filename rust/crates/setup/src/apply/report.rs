use secrecy::SecretString;
use std::fmt::Display;

/// What a run made and what it could not.
#[derive(Debug, Default)]
pub struct Report {
    /// `OPENWEBUI_<ACCOUNT>_TOKEN` and the API key of each service account, and
    /// `OPENWEBUI_<ACCOUNT>_PASSWORD` and its password.
    pub keys: Vec<(String, SecretString)>,
    /// One line for each item that could not be applied.
    pub failures: Vec<String>,
}

impl Report {
    pub(super) fn failed(&mut self, item: impl Display, reason: impl Display) {
        tracing::error!("{item}: {reason}");
        self.failures.push(format!("{item}: {reason}"));
    }
}
