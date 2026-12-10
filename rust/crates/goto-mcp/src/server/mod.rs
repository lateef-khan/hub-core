//! The MCP server: six read-only tools over streamable HTTP at `/mcp`.

mod goto_mcp_server;

use std::sync::Arc;

use axum::Router;
use hub_mcp::HttpOptions;

use crate::stats::Stats;

pub use goto_mcp_server::GoToMcpServer;

/// The router with the MCP endpoint at `/mcp`.
pub fn router(stats: Arc<Stats>, options: HttpOptions) -> Router {
    hub_mcp::router(GoToMcpServer::new(stats), options)
}
