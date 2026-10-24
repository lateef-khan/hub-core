use std::future::Future;

use uuid::Uuid;

use super::{Hit, SearchRequest, StoreError};

/// Where the cards live. The searcher asks; the store does the network work.
pub trait Store: Send + Sync + 'static {
    /// The vector of `text`.
    fn embed(&self, text: &str) -> impl Future<Output = Result<Vec<f32>, StoreError>> + Send;

    /// The best cards for `request`, best first.
    fn search(
        &self,
        request: &SearchRequest,
    ) -> impl Future<Output = Result<Vec<Hit>, StoreError>> + Send;

    /// The cards stored under these point ids; ids with no card are left out.
    fn fetch(&self, ids: &[Uuid]) -> impl Future<Output = Result<Vec<Hit>, StoreError>> + Send;
}
