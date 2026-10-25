//! The web chat feature. Chatwoot's agent bot posts a website visitor's messages to it, it asks
//! an Open WebUI model in a saved chat per conversation, and posts the answer back. The model
//! can hand the conversation to staff through the tools in `POST /tool`.

pub mod app;
pub mod assistant;
mod conversation;
mod glue_feature;
mod hours;
pub mod settings;
mod tools;
pub mod webhook;

pub use glue_feature::GlueFeature;
