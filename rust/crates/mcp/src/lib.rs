//! The HTTP side every MCP server of the hub shares: streamable HTTP at `/mcp`, the host names it
//! answers to, and the bearer token.

mod bearer;
mod http_options;

use std::sync::Arc;

use axum::Router;
use axum::middleware::from_fn_with_state;
use rmcp::ServerHandler;
use rmcp::transport::streamable_http_server::{
    StreamableHttpServerConfig, StreamableHttpService, session::local::LocalSessionManager,
};

pub use http_options::HttpOptions;

/// The host names of a setting that lists them separated by commas, such as
/// `hub-agents:8801, localhost`.
pub fn host_names(list: Option<&str>) -> Vec<String> {
    list.iter()
        .flat_map(|hosts| hosts.split(','))
        .map(str::trim)
        .filter(|host| !host.is_empty())
        .map(str::to_owned)
        .collect()
}

/// The router with the MCP endpoint at `/mcp`.
///
/// Every request is answered on its own, as plain JSON, so a restart loses no session and the
/// caller never has to open an event stream.
pub fn router<S>(server: S, options: HttpOptions) -> Router
where
    S: ServerHandler + Clone + Send + Sync + 'static,
{
    let mut http = StreamableHttpServerConfig::default()
        .with_legacy_session_mode(false)
        .with_json_response(true)
        .with_sse_keep_alive(None);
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
