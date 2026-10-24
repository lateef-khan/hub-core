/// Why a call to ERPNext failed.
#[derive(Debug, thiserror::Error)]
pub enum ErpError {
    /// ERPNext answered with a status that is not a success.
    #[error("ERPNext answered {status}")]
    Api { status: u16 },
    /// The call never got an answer.
    #[error("could not reach ERPNext: {0}")]
    Http(#[from] reqwest::Error),
    /// ERPNext's answer is not the JSON that was expected.
    #[error("ERPNext JSON could not be read: {0}")]
    Json(#[from] serde_json::Error),
}
