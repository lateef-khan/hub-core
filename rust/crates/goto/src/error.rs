/// Why a GoTo call failed.
#[derive(Debug, thiserror::Error)]
pub enum Error {
    /// GoTo answered with a status that is not a success.
    #[error("GoTo answered {status}: {body}")]
    Api { status: u16, body: String },
    /// The call never got an answer, or the answer ran out of time.
    #[error("could not reach GoTo: {0}")]
    Http(#[from] reqwest::Error),
    /// The retry layer failed before or after the call.
    #[error("GoTo call failed: {0}")]
    Middleware(String),
    /// GoTo's answer is not JSON, or a request body could not be written.
    #[error("GoTo JSON could not be read or written: {0}")]
    Json(#[from] serde_json::Error),
    /// GoTo's answer is JSON, but not of the shape the SDK reads: a field it needs is missing
    /// or of the wrong type.
    #[error("{0}")]
    Malformed(String),
    /// GoTo took the subscription call but did not subscribe the channel.
    #[error("GoTo did not subscribe the channel: {0}")]
    SubscriptionRefused(String),
    /// The token host answered without an access token.
    #[error("GoTo's token host answered without an access_token")]
    NoAccessToken,
    /// A call that is about the account was made on a client with no account key.
    #[error("the GoTo account key is not set")]
    MissingAccountKey,
    /// A credential needed to sign in is empty.
    #[error("the GoTo {0} is not set")]
    MissingCredential(&'static str),
    /// A token holds characters that cannot go in an HTTP header.
    #[error("a token is not a valid HTTP header value")]
    InvalidToken,
    /// A list kept answering with a next page marker.
    #[error("GoTo listed more than {0} pages")]
    TooManyPages(usize),
}

impl From<reqwest_middleware::Error> for Error {
    fn from(error: reqwest_middleware::Error) -> Self {
        match error {
            reqwest_middleware::Error::Reqwest(error) => Self::Http(error),
            reqwest_middleware::Error::Middleware(error) => Self::Middleware(error.to_string()),
        }
    }
}
