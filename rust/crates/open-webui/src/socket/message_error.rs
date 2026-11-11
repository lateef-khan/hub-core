use serde::Deserialize;

use super::ModelError;

/// The `chat:message:error` data: the model failed. Open WebUI sends `done: true` when the reply
/// ends here, and none when an error comes after a tool ran; the ask ends on either.
#[derive(Debug, Clone, PartialEq, Deserialize)]
pub(crate) struct MessageError {
    pub error: ModelError,
}
