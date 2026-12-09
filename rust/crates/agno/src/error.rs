/// Why an Agno call failed. The text never holds the key, a run note or the message.
#[derive(Debug, thiserror::Error)]
pub enum Error {
    /// Agno answered with a status that is not a success: 401 for a note it does not take, 403
    /// for a note without the scope, 404 for an unknown agent or session.
    #[error("Agno answered {status}: {body}")]
    Api { status: u16, body: String },
    /// The call never got an answer.
    #[error("could not reach Agno: {0}")]
    Http(#[from] reqwest::Error),
    /// Agno's answer, or a request body, is not the JSON that was expected.
    #[error("Agno JSON could not be read or written: {0}")]
    Json(#[from] serde_json::Error),
    /// The event stream broke off in the middle of an event.
    #[error("Agno's event stream could not be read: {0}")]
    Stream(String),
    /// The event stream ended before the run did.
    #[error("Agno's event stream ended before the run did")]
    StreamEnded,
    /// The answer did not arrive within the wait. The run was cancelled.
    #[error("no answer within the wait")]
    Timeout,
    /// Agno reported that the run failed, or that one of a workflow's steps did.
    #[error("the run failed: {0}")]
    RunFailed(String),
    /// The run was cancelled before its answer.
    #[error("the run was cancelled: {0}")]
    Cancelled(String),
    /// The run waits for a person's yes, which this client cannot give. The run was cancelled.
    #[error("the run waits for a person's yes")]
    Paused,
    /// The run ended with no answer.
    #[error("the answer is empty")]
    EmptyAnswer,
    /// The key is not an Ed25519 private key in PKCS#8 PEM, or a note could not be signed with it.
    #[error("the run key cannot sign: {0}")]
    InvalidKey(String),
}
