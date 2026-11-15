//! Writes a call into its Chatwoot conversation, in order.

mod desk_message;
mod phone_conversation;
mod writer;

pub use desk_message::DeskMessage;
pub use writer::write;

/// The hidden Chatwoot pair (`content_attributes`) on every private note a transfer leaves, so
/// the note is found by this pair and not by words the model wrote.
pub const TRANSFER_NOTE_KEY: &str = "hub_core_note";
/// The value of [`TRANSFER_NOTE_KEY`] on a transfer note.
pub const TRANSFER_NOTE_VALUE: &str = "transfer";
