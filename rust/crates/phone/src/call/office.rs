use async_trait::async_trait;

/// The office hours, as far as a call needs them.
#[async_trait]
pub trait Office: Send + Sync + 'static {
    /// Whether the office is open now. None when the hours cannot be read.
    async fn is_open(&self) -> Option<bool>;
}
