//! The MCP server: the `search` tool over streamable HTTP at `/mcp`.

mod kb_server;
mod utils;

use std::sync::Arc;

use axum::Router;
use hub_mcp::HttpOptions;

use crate::config::Config;
use crate::search::{Searcher, Store};

pub use kb_server::KbServer;

/// The router with the MCP endpoint at `/mcp`.
pub fn router<S: Store>(
    searcher: Arc<Searcher<S>>,
    config: &Config,
    options: HttpOptions,
) -> Router {
    hub_mcp::router(KbServer::new(searcher, config), options)
}
