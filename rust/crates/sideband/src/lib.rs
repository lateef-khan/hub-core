//! The phone feature. OpenAI's GPT-Live answers a phone call and hands every question to this
//! program, which asks an Open WebUI model in a saved chat per call, reads the answer back
//! through the voice, and writes the call into Chatwoot.

pub mod app;
pub mod assistant;
mod brief;
pub mod call;
pub mod departments;
pub mod desk;
mod hours;
pub mod ledger;
pub mod live;
pub mod phone_file;
pub mod phone_system;
pub mod scripted_caller;
pub mod settings;
mod sideband_feature;
pub mod sip;
pub mod tools;
mod watchdog;

pub use sideband_feature::SidebandFeature;
