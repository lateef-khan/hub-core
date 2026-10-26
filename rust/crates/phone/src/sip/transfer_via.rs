use std::sync::Arc;

use crate::phone_system::PhoneSystem;

/// Who puts a SIP call through to staff.
#[derive(Clone)]
pub enum TransferVia {
    /// The phone system transfers the bridge's web call, which the bridge named in the
    /// `X-GoTo-Call-Id` header of the incoming call.
    Goto {
        phone: Arc<dyn PhoneSystem>,
        goto_call_id: Option<String>,
    },
    /// OpenAI refers the call to the extension, and the bridge passes it on.
    SipRefer,
}

impl std::fmt::Debug for TransferVia {
    fn fmt(&self, formatter: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            Self::Goto { goto_call_id, .. } => formatter
                .debug_struct("Goto")
                .field("goto_call_id", goto_call_id)
                .finish_non_exhaustive(),
            Self::SipRefer => formatter.write_str("SipRefer"),
        }
    }
}
