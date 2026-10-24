use std::sync::Arc;

use async_trait::async_trait;

use super::Sessions;
use crate::call::{Leg, LegError};

/// A real call, held at the live API.
pub struct SipLeg {
    pub sessions: Arc<dyn Sessions>,
    pub call_id: String,
}

#[async_trait]
impl Leg for SipLeg {
    async fn hang_up(&self) -> Result<(), LegError> {
        self.sessions
            .hang_up(&self.call_id)
            .await
            .map_err(|error| LegError(error.to_string()))
    }
}

impl std::fmt::Debug for SipLeg {
    fn fmt(&self, formatter: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        formatter
            .debug_struct("SipLeg")
            .field("call_id", &self.call_id)
            .finish_non_exhaustive()
    }
}
