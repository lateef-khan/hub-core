#[derive(Debug, thiserror::Error)]
pub enum PhoneFileError {
    #[error("could not read {path}: {reason}")]
    Read { path: String, reason: String },
    #[error("{path} is not a valid phone file: {reason}")]
    Parse { path: String, reason: String },
}
