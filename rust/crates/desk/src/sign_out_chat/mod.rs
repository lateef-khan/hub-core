//! The sign-out page the ERP's sign-out loads in a hidden frame on the hub's own origin, where
//! Open WebUI keeps its sign-in.

use axum::Router;
use axum::http::header::{CACHE_CONTROL, CONTENT_TYPE};
use axum::response::IntoResponse;
use axum::routing::get;

const PAGE: &str = include_str!("page.html");

/// `GET /desk/sign-out-chat`: public, since whoever signs out has no password to give.
#[derive(Debug)]
pub struct SignOutChat;

impl SignOutChat {
    pub fn router() -> Router {
        Router::new().route("/desk/sign-out-chat", get(page))
    }
}

async fn page() -> impl IntoResponse {
    (
        [
            (CONTENT_TYPE, "text/html; charset=utf-8"),
            (CACHE_CONTROL, "no-store"),
        ],
        PAGE,
    )
}
