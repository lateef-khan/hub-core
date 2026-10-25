//! GPT-Live's live session protocol: the events it sends, the events the program sends back,
//! and the WebSocket that carries both.

mod append_kind;
mod connection;
mod live_error;
mod live_event;
mod outbox;

pub use append_kind::AppendKind;
pub use connection::{Connection, connect};
pub use live_error::LiveError;
pub use live_event::LiveEvent;
pub use outbox::Outbox;
