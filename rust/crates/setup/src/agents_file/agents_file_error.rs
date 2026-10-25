use std::path::PathBuf;

/// Why `agents.yaml` or a prompt file could not be used.
#[derive(Debug, thiserror::Error)]
pub enum AgentsFileError {
    #[error("cannot read {path}: {source}")]
    Read {
        path: PathBuf,
        source: std::io::Error,
    },
    #[error("{path} is not valid: {source}")]
    Parse {
        path: PathBuf,
        source: serde_norway::Error,
    },
    #[error("the agent {agent} names no group, so only an administrator could use it")]
    NoGroups { agent: String },
    #[error("the agent {agent} uses the server {server}, which the file does not define")]
    UnknownServer { agent: String, server: String },
}
