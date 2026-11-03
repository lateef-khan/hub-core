use std::sync::Arc;

use async_trait::async_trait;

use super::App;
use crate::call::Office;

/// The hours inbox of the app, as a call reads it.
pub(crate) struct AppOffice<A>(pub Arc<App<A>>);

#[async_trait]
impl<A: Send + Sync + 'static> Office for AppOffice<A> {
    async fn is_open(&self) -> Option<bool> {
        match self.0.office_hours().await {
            Ok(hours) => Some(hours.open),
            Err(error) => {
                tracing::warn!(%error, "the office hours could not be read");
                None
            }
        }
    }
}
