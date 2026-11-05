//! The phone feature. A voice provider (`voice_provider`; OpenAI's GPT-Live is the only one built)
//! answers a phone call and hands every question to this program, which asks an Open WebUI model in
//! a saved chat per call, reads the answer back through the voice, and writes the call into
//! Chatwoot.

pub mod app;
pub mod assistant;
mod brief;
pub mod call;
pub mod departments;
pub mod desk;
pub mod handoff_note;
mod hours;
pub mod ledger;
pub mod live;
mod phone_feature;
pub mod phone_file;
pub mod phone_system;
pub mod scripted_caller;
pub mod settings;
pub mod sip;
pub mod tools;
pub mod voice_provider;
mod watchdog;

pub use phone_feature::PhoneFeature;
