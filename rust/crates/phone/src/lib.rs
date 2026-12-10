//! The phone feature. A voice provider (`voice_provider`; OpenAI's GPT-Live is the only one built)
//! answers a phone call and hands every question to this program, which asks whoever answers the
//! line in one session per call (an Open WebUI model in a saved chat, or an agent of the Hub's
//! AgentOS in an Agno session), reads the answer back through the voice, and writes the call into
//! Chatwoot.

pub mod app;
pub mod assistant;
pub mod call;
pub mod departments;
pub mod desk;
pub mod handoff_note;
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
