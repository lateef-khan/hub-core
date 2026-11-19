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
    #[error("the agent {agent} lists {name} as a skill and as a pinned part; it can be only one")]
    PinnedAndSkill { agent: String, name: String },
    #[error(
        "the agent {agent} names {name}, which is not a skill name: use lower-case letters, digits, - and _"
    )]
    BadSkillName { agent: String, name: String },
    #[error("the agent {agent} has a blank base_model: name a model or leave the key out")]
    BlankBaseModel { agent: String },
    #[error(
        "the agent {agent} has a blank fallback model: name a model or take it out of the list"
    )]
    BlankFallbackModel { agent: String },
    #[error(
        "the agent {agent} lists the fallback model {model} twice (names that differ only in case or punctuation are the same)"
    )]
    DuplicateFallbackModel { agent: String, model: String },
    #[error("the agent {agent} lists {model} as a fallback model, but it is already built on it")]
    OwnFallbackModel { agent: String, model: String },
    #[error("the agent {agent} uses the server {server}, which the file does not define")]
    UnknownServer { agent: String, server: String },
    #[error(
        "the agent {agent} gets its own key from a server's agent_headers, so its id may hold only lower-case letters, digits, - and _"
    )]
    BadAgentId { agent: String },
    #[error("the agents {first} and {second} both get the key {key}: rename one")]
    SameAgentKey {
        first: String,
        second: String,
        key: String,
    },
}
