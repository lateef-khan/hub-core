/// Why a call to the ERP failed.
#[derive(Debug, thiserror::Error)]
pub enum ErpError {
    /// The API key or secret holds a character an HTTP header cannot carry.
    #[error("the ERP API key or secret is not valid header text")]
    InvalidKey,
    /// The ERP answered with a status that is not a success.
    #[error("the ERP answered {status}")]
    Api { status: u16 },
    /// The call never got an answer.
    #[error("could not reach the ERP: {0}")]
    Http(#[from] reqwest::Error),
    /// The ERP's answer is not the JSON that was expected.
    #[error("the ERP's JSON could not be read: {0}")]
    Json(#[from] serde_json::Error),
}
