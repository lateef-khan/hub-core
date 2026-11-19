//! The setup program. It reads the company's `agents.yaml` and makes Open WebUI match it: the
//! service accounts and their API keys, one group per role, the hidden base model, one model per
//! agent, one tool connection per agent per MCP server, the Python tools and filter, the skills
//! the agents load on demand, and, for an agent with `terminal: true`, the Hub terminal's
//! connection.
//!
//! The `agent-keys` command reads the file only: it lists the agents that sign in to a server as
//! themselves, for the setup of that server.
//!
//! It is safe to run again: every item is found by name first, and an item that is already as the
//! file says is not written.

mod agent_keys_command;
pub mod agents_file;
pub mod apply;
pub mod logo;
pub mod python_files;
pub mod settings;
mod setup_command;
pub mod skill_files;
pub mod terminal;

pub use agent_keys_command::AgentKeysCommand;
pub use setup_command::SetupCommand;
