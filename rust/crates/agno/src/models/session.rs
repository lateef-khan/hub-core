/// One conversation in Agno: its runs share the history. Agno makes the session on the first run
/// that names it, so a new one costs no call, and the next run with the same value continues it.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Session {
    pub id: String,
    /// Who the conversation is for, such as `chatwoot:12`. It is the run note's `sub`, and Agno
    /// keeps it as the session's user: a session of another user cannot be continued.
    pub user: String,
}

impl Session {
    /// A new session for `user`, with a fresh id.
    pub fn start(user: impl Into<String>) -> Self {
        Self {
            id: uuid::Uuid::new_v4().to_string(),
            user: user.into(),
        }
    }

    /// The session `id` of `user`, to continue it.
    pub fn resume(id: impl Into<String>, user: impl Into<String>) -> Self {
        Self {
            id: id.into(),
            user: user.into(),
        }
    }
}
