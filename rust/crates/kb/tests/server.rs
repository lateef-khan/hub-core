//! The MCP endpoint as Open WebUI calls it: JSON-RPC posts to `/mcp`, with a fake card store.

use std::sync::Arc;

use axum::Router;
use axum::body::Body;
use axum::http::{Request, StatusCode};
use kb::config::Config;
use kb::search::{Hit, SearchRequest, Searcher, Store, StoreError};
use kb::server::{HttpOptions, router};
use qdrant_client::Payload;
use secrecy::SecretString;
use serde_json::{Value, json};
use tokio_util::sync::CancellationToken;
use tower::ServiceExt;
use uuid::Uuid;

struct OneCardStore;

impl Store for OneCardStore {
    async fn embed(&self, _text: &str) -> Result<Vec<f32>, StoreError> {
        Ok(vec![1.0])
    }

    async fn search(&self, _request: &SearchRequest) -> Result<Vec<Hit>, StoreError> {
        Ok(vec![Hit {
            id: "1".into(),
            payload: Payload::try_from(json!({
                "card_id": "x80-reset",
                "body": "Hold Start for five seconds.",
                "source": { "title": "Owner's manual", "locator": "p. 4" },
            }))
            .unwrap()
            .into(),
        }])
    }

    async fn fetch(&self, _ids: &[Uuid]) -> Result<Vec<Hit>, StoreError> {
        Ok(vec![])
    }
}

fn app(options: HttpOptions) -> Router {
    let config: Arc<Config> = Arc::new(
        serde_norway::from_str(
            "
qdrant: { url: 'http://qdrant:6334', collection: cards, vector: dense }
embeddings: { model: text-embedding-3-small, dimensions: 1024 }
fields: { body: body, source: source.title, locator: source.locator }
filterable:
  - { key: model, description: One machine and its year. }
",
        )
        .unwrap(),
    );
    let searcher = Arc::new(Searcher::new(OneCardStore, config.clone()));
    router(searcher, config, options, CancellationToken::new())
}

async fn post(app: Router, token: Option<&str>, body: Value) -> (StatusCode, Value) {
    let mut request = Request::post("/mcp")
        .header("host", "localhost")
        .header("content-type", "application/json")
        .header("accept", "application/json, text/event-stream");
    if let Some(token) = token {
        request = request.header("authorization", format!("Bearer {token}"));
    }
    let response = app
        .oneshot(request.body(Body::from(body.to_string())).unwrap())
        .await
        .unwrap();
    let status = response.status();
    let bytes = axum::body::to_bytes(response.into_body(), usize::MAX)
        .await
        .unwrap();
    (
        status,
        serde_json::from_slice(&bytes).unwrap_or(Value::Null),
    )
}

#[tokio::test]
async fn tools_list_shows_search_with_a_text_argument_per_filter() {
    let body = json!({ "jsonrpc": "2.0", "id": 1, "method": "tools/list" });

    let (status, answer) = post(app(HttpOptions::default()), None, body).await;

    assert_eq!(status, StatusCode::OK);
    let tool = &answer["result"]["tools"][0];
    assert_eq!(tool["name"], "search");
    assert_eq!(tool["inputSchema"]["required"], json!(["query"]));
    assert_eq!(tool["inputSchema"]["properties"]["model"]["type"], "string");
}

#[tokio::test]
async fn search_call_answers_with_the_cards_as_text() {
    let body = json!({
        "jsonrpc": "2.0", "id": 2, "method": "tools/call",
        "params": { "name": "search", "arguments": { "query": "reset the console", "model": "x80-2021" } },
    });

    let (status, answer) = post(app(HttpOptions::default()), None, body).await;

    assert_eq!(status, StatusCode::OK);
    assert_eq!(
        answer["result"]["content"][0]["text"],
        "[1] Source: Owner's manual, p. 4\nHold Start for five seconds.\n\n\
         Name the source document when you use it. Do not invent a link."
    );
}

#[tokio::test]
async fn with_a_token_set_only_the_bearer_gets_in() {
    let options = HttpOptions {
        token: Some(SecretString::from("s3cret")),
        ..HttpOptions::default()
    };
    let body = json!({ "jsonrpc": "2.0", "id": 1, "method": "tools/list" });

    let (without, _) = post(app(options.clone()), None, body.clone()).await;
    let (wrong, _) = post(app(options.clone()), Some("nope"), body.clone()).await;
    let (right, answer) = post(app(options), Some("s3cret"), body).await;

    assert_eq!(without, StatusCode::UNAUTHORIZED);
    assert_eq!(wrong, StatusCode::UNAUTHORIZED);
    assert_eq!(right, StatusCode::OK);
    assert_eq!(answer["result"]["tools"][0]["name"], "search");
}
