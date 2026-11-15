use axum::Router;
use axum::body::Bytes;
use axum::http::StatusCode;
use axum::response::{IntoResponse, Response};
use axum::routing::post;
use chrono::Utc;
use serde_json::json;

use crate::OpenNowRequest;

/// `POST /open_now`. A request that is not a valid schedule gets 422 and `{ "error": "..." }`
/// that says what to fix.
pub fn router() -> Router {
    Router::new().route("/open_now", post(open_now))
}

async fn open_now(body: Bytes) -> Response {
    let answer = serde_json::from_slice::<OpenNowRequest>(&body)
        .map_err(|error| error.to_string())
        .and_then(|request| {
            request
                .schedule
                .open_now(request.now.unwrap_or_else(Utc::now))
        });
    match answer {
        Ok(answer) => axum::Json(answer).into_response(),
        Err(error) => (
            StatusCode::UNPROCESSABLE_ENTITY,
            axum::Json(json!({ "error": error })),
        )
            .into_response(),
    }
}
