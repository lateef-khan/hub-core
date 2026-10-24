use serde::Deserialize;

use super::ConversationStatus;

#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct ToggleStatusResponse {
    pub success: Option<bool>,
    pub conversation_id: u64,
    pub current_status: ConversationStatus,
}
