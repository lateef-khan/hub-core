//! The chat feature. Chatwoot's agent bot posts the messages written in the company's chat inboxes
//! to it, it asks each inbox's Open WebUI model in a saved chat per conversation, and posts the
//! answer back. The model can hand the conversation to staff through the tools in `POST /tool`.
//! The chats are the inboxes the company's inbox file says `chat <model>` for; the channel of the
//! inbox does not matter.

pub mod app;
pub mod assistant;
mod chat_feature;
mod conversation;
pub mod settings;
mod tools;
pub mod webhook;

pub use chat_feature::ChatFeature;
