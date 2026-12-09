//! The MCP server: four read-only tools over streamable HTTP at `/mcp`.

mod call_stats_server;

use std::sync::Arc;

use axum::Router;
use hub_mcp::HttpOptions;

use crate::stats::Stats;

pub use call_stats_server::CallStatsServer;

/// The router with the MCP endpoint at `/mcp`.
pub fn router(stats: Arc<Stats>, options: HttpOptions) -> Router {
    hub_mcp::router(CallStatsServer::new(stats), options)
}
