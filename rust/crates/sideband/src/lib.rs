//! The phone program. OpenAI's GPT-Live answers a phone call and hands every question to this
//! program, which asks an Open WebUI model in a saved chat per call, reads the answer back
//! through the voice, and writes the call into Chatwoot.

pub mod app;
pub mod assistant;
pub mod call;
pub mod desk;
mod hours;
pub mod ledger;
pub mod live;
pub mod phone_file;
pub mod settings;
pub mod sip;
pub mod tools;
