//! The MCP server: the `search` tool over streamable HTTP at `/mcp`.

mod bearer;
mod kb_server;
mod utils;

use std::sync::Arc;

use axum::Router;
use axum::middleware::from_fn_with_state;
use rmcp::transport::streamable_http_server::{
    StreamableHttpServerConfig, StreamableHttpService, session::local::LocalSessionManager,
};
use tokio_util::sync::CancellationToken;

use crate::config::Config;
use crate::search::{Searcher, Store};

pub use kb_server::KbServer;

/// What the HTTP side of the server needs besides the search.
#[derive(Debug, Clone, Default)]
pub struct HttpOptions {
    /// A caller must send this as a bearer token.
    pub token: Option<String>,
    /// Host names the server answers to. Empty keeps the library's default of loopback names.
    pub allowed_hosts: Vec<String>,
}

/// The router with the MCP endpoint at `/mcp`.
///
/// Every request is answered on its own, as plain JSON, so a restart loses no session and the
/// caller never has to open an event stream.
pub fn router<S: Store>(
    searcher: Arc<Searcher<S>>,
    config: Arc<Config>,
    options: HttpOptions,
    shutdown: CancellationToken,
) -> Router {
    let server = KbServer::new(searcher, &config);
    let mut http = StreamableHttpServerConfig::default()
        .with_legacy_session_mode(false)
        .with_json_response(true)
        .with_sse_keep_alive(None)
        .with_cancellation_token(shutdown);
    if !options.allowed_hosts.is_empty() {
        http = http.with_allowed_hosts(options.allowed_hosts);
    }
    let service = StreamableHttpService::new(
        move || Ok(server.clone()),
        Arc::new(LocalSessionManager::default()),
        http,
    );
    Router::new()
        .nest_service("/mcp", service)
        .layer(from_fn_with_state(options.token, bearer::require))
}
