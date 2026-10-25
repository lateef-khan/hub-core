//! The phone log feature. GoTo posts each call event to its webhook; the program copies each
//! ended call into Chatwoot's Phone inbox as a private note, tells staff when a caller who asked
//! for a person is on the phone, gives the conversation to whoever answers, and keeps GoTo's
//! webhook channel alive.

pub mod call;
pub mod call_log;
mod calls_feature;
pub mod channel;
mod clock;
mod company_lines;
mod error;
pub mod event_queue;
pub mod event_reader;
pub mod pause;
pub mod phone_desk;
pub mod ring_alert;
mod seen;
pub mod settings;
pub mod staff;
mod timed_cache;
mod utils;
pub mod webhook;

pub use calls_feature::CallsFeature;
pub use clock::{Clock, system_clock};
pub use company_lines::CompanyLines;
pub use error::Error;
