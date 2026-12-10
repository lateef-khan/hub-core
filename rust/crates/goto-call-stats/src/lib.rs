//! GoTo call stats: an MCP server that counts a company's GoTo Connect calls for reports. Six
//! read-only tools: `call_stats`, `queue_stats`, `list_calls`, `phone_directory`, and
//! `queue_callers` and `agent_stats` for GoTo's Contact Center boards. The counting is done
//! here, so the numbers are exact; the caller's model only reads them.

mod directory;
mod goto_call_stats_feature;
mod keeper;
mod limiter;
pub mod queue_cache;
pub mod server;
pub mod settings;
pub mod stats;
pub mod tools;
mod utils;

pub use goto_call_stats_feature::GoToCallStatsFeature;
