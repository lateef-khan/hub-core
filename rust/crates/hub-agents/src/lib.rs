//! The Hub's one program. `serve` runs the features side by side, `setup` makes Open WebUI match
//! the company's agents file, and `health` asks a running `serve` how it is.

pub mod chat_sweep;
pub mod cli;
pub mod crypto_provider;
pub mod health_command;
pub mod hub;
pub mod serve;
pub mod settings;
