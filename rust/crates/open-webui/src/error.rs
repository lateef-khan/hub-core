/// Why an Open WebUI call failed.
#[derive(Debug, thiserror::Error)]
pub enum Error {
    /// Open WebUI answered with a status that is not a success.
    #[error("Open WebUI answered {status}: {body}")]
    Api { status: u16, body: String },
    /// The call never got an answer.
    #[error("could not reach Open WebUI: {0}")]
    Http(#[from] reqwest::Error),
    /// The retry layer failed before or after the call.
    #[error("Open WebUI call failed: {0}")]
    Middleware(String),
    /// Open WebUI's answer, or a request body, is not the JSON that was expected.
    #[error("Open WebUI JSON could not be read or written: {0}")]
    Json(#[from] serde_json::Error),
    /// Open WebUI answered, but not with the fields this SDK needs.
    #[error("Open WebUI answered something unexpected: {0}")]
    Unexpected(String),
    /// The model's answer did not arrive within the wait.
    #[error("no answer within the wait")]
    Timeout,
    /// The socket dropped, or Open WebUI restarted, before the answer arrived.
    #[error("the socket to Open WebUI closed before the answer")]
    SocketClosed,
    /// The socket could not be opened or Open WebUI refused it.
    #[error("the socket to Open WebUI could not be opened: {0}")]
    Socket(String),
    /// Another ask is already waiting for an answer in the same chat.
    #[error("another ask is already waiting in this chat")]
    ChatBusy,
    /// Open WebUI reported that the model failed.
    #[error("the model failed: {0}")]
    ModelFailed(String),
    /// The answer holds no text and no tool output to use in its place.
    #[error("the answer holds no text")]
    EmptyAnswer,
    /// A token holds characters that cannot go in an HTTP header.
    #[error("a token is not a valid HTTP header value")]
    InvalidToken,
    /// The chat list kept giving pages.
    #[error("Open WebUI listed more than {0} pages of chats")]
    TooManyPages(u32),
}

impl Error {
    /// Open WebUI says "not found" in different ways: 404, or 401/400 with its not-found text.
    pub(crate) fn is_not_found(&self) -> bool {
        match self {
            Self::Api { status: 404, .. } => true,
            Self::Api {
                status: 400 | 401,
                body,
            } => {
                let body = body.to_lowercase();
                body.contains("not found") || body.contains("could not find")
            }
            _ => false,
        }
    }
}

impl From<reqwest_middleware::Error> for Error {
    fn from(error: reqwest_middleware::Error) -> Self {
        match error {
            reqwest_middleware::Error::Reqwest(error) => Self::Http(error),
            reqwest_middleware::Error::Middleware(error) => Self::Middleware(error.to_string()),
        }
    }
}
