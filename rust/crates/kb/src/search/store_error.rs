/// Why the store could not answer.
#[derive(Debug, thiserror::Error)]
pub enum StoreError {
    #[error("the question could not be embedded: {0}")]
    Embed(String),
    #[error("the card store failed: {0}")]
    Query(String),
}
