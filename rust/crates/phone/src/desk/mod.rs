//! Writes a call into its Chatwoot conversation, in order.

mod desk_message;
mod phone_conversation;
mod writer;

pub use desk_message::DeskMessage;
pub use writer::write;
