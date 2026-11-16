//! The private note a hand-off to staff leaves in a Chatwoot conversation. Web chat and phone
//! post it the same way, so it is written once.

mod blank_note;
mod staff_note;

pub use blank_note::BlankNote;
pub use staff_note::StaffNote;
