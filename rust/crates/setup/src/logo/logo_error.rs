use std::path::PathBuf;

/// Why the brand logo cannot be the agents' picture.
#[derive(Debug, thiserror::Error)]
pub enum LogoError {
    #[error("cannot read the logo {path}: {source}")]
    Read {
        path: PathBuf,
        source: std::io::Error,
    },
    #[error("the logo {path} cannot be a model picture: {reason}")]
    Unsupported { path: PathBuf, reason: &'static str },
}
