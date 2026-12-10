//! The company's Chatwoot inboxes. The company lists them by name in its inbox file
//! (`chatwoot/inboxes.tsv`); `just chatwoot setup` makes them from it, and each feature that writes
//! in an inbox reads the same file and looks the names up in Chatwoot when it starts. So no inbox
//! id is typed into any setting.
//!
//! The file has one inbox per line, the columns separated by tabs: the name, the channel, who
//! answers it, and for a Website inbox the site's address. A line that starts with `#` and a
//! blank line are skipped. Who answers it is `staff`, `phone` (the phone and the call log; one
//! inbox at most) or `chat <model>` (the chat feature, with that Open WebUI model, or with the Agno
//! agent that `agno:<agent>` names). The channel
//! and the address are read only by `just chatwoot setup`.

mod answered_by;
mod found_inbox;
mod found_inboxes;
mod inbox_file;
mod inbox_file_error;
mod inbox_file_settings;
mod listed_inbox;
mod utils;

pub use answered_by::AnsweredBy;
pub use found_inbox::FoundInbox;
pub use found_inboxes::FoundInboxes;
pub use inbox_file::InboxFile;
pub use inbox_file_error::InboxFileError;
pub use listed_inbox::ListedInbox;
