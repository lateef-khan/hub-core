//! The setup program. It reads the company's `agents.yaml` and makes Open WebUI match it: the
//! service accounts and their API keys, one group per role, the hidden base model, one model per
//! agent, one tool connection per agent per MCP server, and the Python tools and filter.
//!
//! It is safe to run again: every item is found by name first, and an item that is already as the
//! file says is not written.

pub mod agents_file;
pub mod apply;
pub mod logo;
pub mod python_files;
pub mod settings;
mod setup_command;

pub use setup_command::SetupCommand;
