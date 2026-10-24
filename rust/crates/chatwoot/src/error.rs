/// Why a Chatwoot call failed.
#[derive(Debug, thiserror::Error)]
pub enum Error {
    /// Chatwoot answered with a status that is not a success.
    #[error("Chatwoot answered {status}: {body}")]
    Api { status: u16, body: String },
    /// The call never got an answer.
    #[error("could not reach Chatwoot: {0}")]
    Http(#[from] reqwest::Error),
    /// The retry layer failed before or after the call.
    #[error("Chatwoot call failed: {0}")]
    Middleware(String),
    /// Chatwoot's answer, or a request body, is not the JSON that was expected.
    #[error("Chatwoot JSON could not be read or written: {0}")]
    Json(#[from] serde_json::Error),
    /// A Platform API call was made on a client that has no platform token.
    #[error("the Platform API token is not set")]
    MissingPlatformToken,
    /// A token holds characters that cannot go in an HTTP header.
    #[error("a token is not a valid HTTP header value")]
    InvalidToken,
}

impl From<reqwest_middleware::Error> for Error {
    fn from(error: reqwest_middleware::Error) -> Self {
        match error {
            reqwest_middleware::Error::Reqwest(error) => Self::Http(error),
            reqwest_middleware::Error::Middleware(error) => Self::Middleware(error.to_string()),
        }
    }
}
