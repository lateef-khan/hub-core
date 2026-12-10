use super::ChatInbox;

/// What the program is set up with besides its clients.
#[derive(Debug, Clone)]
pub struct AppOptions {
    /// The inboxes the feature answers, each with who answers it; the events of every other inbox
    /// are ignored.
    pub chats: Vec<ChatInbox>,
}
