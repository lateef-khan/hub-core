/// Why a program's settings could not be read.
#[derive(Debug, Clone, PartialEq, Eq, thiserror::Error)]
pub enum SettingsError {
    /// A required setting has no environment variable.
    #[error("{name} is not set")]
    Missing { name: String },
    /// A setting is set but its value does not fit.
    #[error("{name} is not valid: {reason}")]
    Invalid { name: String, reason: String },
}
