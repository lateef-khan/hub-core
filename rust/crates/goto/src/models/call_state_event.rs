use serde::Deserialize;

use super::{CallMetadata, CallState};

/// The content of a `call-state` notification: one change in a call.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct CallStateEvent {
    pub metadata: CallMetadata,
    pub state: CallState,
}
