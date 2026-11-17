/// Why the inbox file could not be read, or its inboxes not be found in Chatwoot.
#[derive(Debug, thiserror::Error)]
pub enum InboxFileError {
    #[error("could not read the inbox file {path}: {reason}")]
    Read { path: String, reason: String },
    #[error("line {line} of the inbox file {path}: {reason}")]
    Line {
        path: String,
        line: usize,
        reason: String,
    },
    #[error("could not list the Chatwoot inboxes: {0}")]
    Chatwoot(#[from] chatwoot::Error),
    #[error(
        "Chatwoot has more than one inbox named '{name}' (ids {ids:?}); rename all but one in Chatwoot"
    )]
    SameName { name: String, ids: Vec<u64> },
    #[error(
        "Chatwoot has no inbox named {names:?} yet; run `just chatwoot setup`, or connect it in Chatwoot"
    )]
    NoneInChatwoot { names: Vec<String> },
}
