use hub_settings::Answerer;

/// One chat the company lists: a Chatwoot inbox, and who answers it.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ChatInbox {
    pub inbox: u64,
    pub answerer: Answerer,
}
