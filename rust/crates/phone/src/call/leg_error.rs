/// Why the phone side refused or could not be reached.
#[derive(Debug, thiserror::Error)]
#[error("{0}")]
pub struct LegError(pub String);
