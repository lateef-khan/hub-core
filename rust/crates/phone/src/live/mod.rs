//! GPT-Live's live session protocol: the events it sends, the events the program sends back,
//! and the WebSocket that carries both.

mod append_kind;
mod client_event;
mod connection;
mod live_error;
mod live_event;
mod outbox;
mod session_config;
mod session_fault;
mod utils;

pub use append_kind::AppendKind;
pub use client_event::ClientEvent;
pub use connection::{Connection, connect};
pub use live_error::LiveError;
pub use live_event::LiveEvent;
pub use outbox::Outbox;
pub use session_config::SessionConfig;
pub use session_fault::SessionFault;
