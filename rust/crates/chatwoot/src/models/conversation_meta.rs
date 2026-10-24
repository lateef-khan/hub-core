use serde::Deserialize;

use super::{Contact, Team};

#[derive(Debug, Clone, PartialEq, Deserialize)]
pub struct ConversationMeta {
    pub sender: Option<Contact>,
    pub team: Option<Team>,
    pub channel: Option<String>,
}
