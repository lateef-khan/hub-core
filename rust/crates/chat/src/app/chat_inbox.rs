/// One chat the company lists: a Chatwoot inbox, and the Open WebUI model that answers it.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ChatInbox {
    pub inbox: u64,
    pub model: String,
}
