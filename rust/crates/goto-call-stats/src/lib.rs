//! GoTo call stats: an MCP server that counts a company's GoTo Connect calls for reports. Four
//! read-only tools: `call_stats`, `queue_stats`, `list_calls` and `phone_directory`. The
//! counting is done here, so the numbers are exact; the caller's model only reads them.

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
