mod support;

use std::time::Duration;

use axum::body::Body;
use axum::http::{Request, StatusCode};
use hub_agents::hub::Hub;
use hub_agents::serve::Serve;
use hub_agents::settings::HubSettings;
use hub_host::HostContext;
use serde_json::json;
use support::{get, once_started, with_env};
use tokio::net::TcpListener;

async fn listener() -> (TcpListener, u16) {
    let listener = TcpListener::bind(("127.0.0.1", 0)).await.unwrap();
    let port = listener.local_addr().unwrap().port();
    (listener, port)
}

fn start_hub() -> (Hub, HostContext) {
    let ctx = HostContext::default();
    let hub = Hub::start(&HubSettings::load().unwrap(), &ctx);
    (hub, ctx)
}

#[test]
fn the_private_port_answers_health_and_the_public_port_does_not() {
    with_env(&[], || async {
        let (hub, ctx) = start_hub();
        let (public, public_port) = listener().await;
        let (private, private_port) = listener().await;
        let serving =
            tokio::spawn(Serve::new(ctx.clone(), Duration::from_secs(1), public, private).run(hub));

        let private_health = reqwest::get(format!("http://127.0.0.1:{private_port}/health"))
            .await
            .unwrap();
        assert_eq!(private_health.status(), 200);
        let public_health = reqwest::get(format!("http://127.0.0.1:{public_port}/health"))
            .await
            .unwrap();
        assert_eq!(public_health.status(), 404);

        ctx.shutdown.cancel();
        tokio::time::timeout(Duration::from_secs(5), serving)
            .await
            .expect("serve ends after the cancel")
            .unwrap()
            .unwrap();
    });
}

#[test]
fn health_lists_features_with_no_settings_as_off() {
    with_env(&[], || async {
        let (hub, _ctx) = start_hub();
        tokio::time::sleep(Duration::from_millis(200)).await;

        let (status, body) = get(&hub.private(), "/health").await;

        assert_eq!(status, StatusCode::OK);
        assert_eq!(body["status"], "degraded");
        assert_eq!(
            body["features"]["kb"],
            json!({ "state": "off", "reason": "OPENWEBUI_KB_CONFIG is not set" })
        );
    });
}

#[test]
fn a_feature_kept_off_is_named_and_does_not_degrade_the_status() {
    with_env(&[("OPENWEBUI_HUB_OFF", "kb,desk,calls,glue")], || async {
        let (hub, _ctx) = start_hub();

        let (_, body) = get(&hub.private(), "/health").await;

        assert_eq!(body["status"], "ok");
        assert_eq!(
            body["features"]["kb"],
            json!({ "state": "disabled", "reason": "it is listed in OPENWEBUI_HUB_OFF" })
        );
    });
}

fn kb_request() -> Request<Body> {
    Request::post("/kb/mcp")
        .header("host", "localhost")
        .header("content-type", "application/json")
        .header("accept", "application/json, text/event-stream")
        .body(Body::from(
            json!({ "jsonrpc": "2.0", "id": 1, "method": "tools/list" }).to_string(),
        ))
        .unwrap()
}

/// A knowledge base file in a folder that lives as long as the returned guard.
fn kb_file() -> (tempfile::TempDir, String) {
    let folder = tempfile::tempdir().unwrap();
    let config = folder.path().join("kb.yaml");
    std::fs::write(
        &config,
        "
qdrant: { url: 'http://qdrant:6334', collection: cards, vector: dense }
embeddings: { model: text-embedding-3-small, dimensions: 1024 }
fields: { body: body, source: source.title, locator: source.locator }
",
    )
    .unwrap();
    let path = config.to_str().unwrap().to_owned();
    (folder, path)
}

#[test]
fn the_private_port_serves_the_kb_route_and_the_public_port_does_not() {
    let (_folder, config) = kb_file();
    let vars = [
        ("OPENWEBUI_KB_CONFIG", config.as_str()),
        ("QDRANT_API_KEY", "q"),
        ("OPENAI_API_KEY", "o"),
    ];
    with_env(&vars, || async {
        let (hub, _ctx) = start_hub();

        let (status, body) = once_started(&hub.private(), kb_request).await;
        assert_eq!(status, StatusCode::OK);
        assert_eq!(body["result"]["tools"][0]["name"], "search");

        let (status, _) = support::send(&hub.public(), kb_request()).await;
        assert_eq!(status, StatusCode::NOT_FOUND);

        let (_, health) = get(&hub.private(), "/health").await;
        assert_eq!(health["features"]["kb"], json!({ "state": "running" }));
    });
}

#[test]
fn a_feature_with_missing_settings_is_off_and_the_others_answer() {
    let (_folder, config) = kb_file();
    let vars = [
        ("OPENWEBUI_KB_CONFIG", config.as_str()),
        ("QDRANT_API_KEY", "q"),
        ("OPENAI_API_KEY", "o"),
    ];
    with_env(&vars, || async {
        let (hub, _ctx) = start_hub();

        let (status, _) = once_started(&hub.private(), kb_request).await;
        assert_eq!(status, StatusCode::OK);

        let (_, health) = get(&hub.private(), "/health").await;
        assert_eq!(health["features"]["kb"]["state"], "running");
        assert_eq!(
            health["features"]["desk"],
            json!({ "state": "off", "reason": "OPENWEBUI_DESK_ERP_URL is not set" })
        );
    });
}

const DESK_ENV: [(&str, &str); 11] = [
    ("OPENWEBUI_DESK_ERP_URL", "https://erp.example.test"),
    ("OPENWEBUI_DESK_CLIENT_ID", "desk"),
    ("OPENWEBUI_DESK_CLIENT_SECRET", "s3cret"),
    ("OPENWEBUI_DESK_ROLE", "Desk Staff"),
    ("OPENWEBUI_DESK_PUBLIC_URL", "https://desk.example.test"),
    ("OPENWEBUI_DESK_ERP_API_KEY", "key"),
    ("OPENWEBUI_DESK_ERP_API_SECRET", "secret"),
    ("CHATWOOT_URL", "http://chatwoot.invalid"),
    ("CHATWOOT_ACCOUNT_ID", "1"),
    ("CHATWOOT_ADMIN_TOKEN", "admin"),
    ("CHATWOOT_PLATFORM_TOKEN", "platform"),
];

#[test]
fn the_public_port_serves_the_desk_sign_in_route_and_the_private_port_does_not() {
    with_env(&DESK_ENV, || async {
        let (hub, _ctx) = start_hub();
        let open = || Request::get("/desk/open").body(Body::empty()).unwrap();

        // The sign-in sends the browser on to ERPNext. The route does not wait for the sweep
        // that runs in the background.
        let mut location = None;
        for _ in 0..100 {
            let response = tower::ServiceExt::oneshot(hub.public(), open())
                .await
                .unwrap();
            if response.status() == StatusCode::FOUND {
                location = Some(response.headers()["location"].to_str().unwrap().to_owned());
                break;
            }
            tokio::time::sleep(Duration::from_millis(50)).await;
        }
        let location = location.expect("the desk route answers in five seconds");
        assert!(
            location.starts_with(
                "https://erp.example.test/api/method/frappe.integrations.oauth2.authorize"
            ),
            "{location}"
        );

        let (status, _) = support::send(&hub.private(), open()).await;
        assert_eq!(status, StatusCode::NOT_FOUND);
    });
}

const CALLS_ENV: [(&str, &str); 10] = [
    ("OPENWEBUI_CALLS_PHONE_INBOX_ID", "2"),
    ("OPENWEBUI_CALLS_WEBHOOK_SECRET", "a-long-secret"),
    ("CHATWOOT_URL", "http://chatwoot.invalid"),
    ("CHATWOOT_ACCOUNT_ID", "1"),
    ("CHATWOOT_ADMIN_TOKEN", "admin"),
    ("CHATWOOT_BOT_TOKEN", "bot"),
    ("GOTO_CLIENT_ID", "id"),
    ("GOTO_CLIENT_SECRET", "secret"),
    ("GOTO_PERSONAL_ACCESS_TOKEN", "pat"),
    ("GOTO_ACCOUNT_KEY", "123"),
];

fn goto_check(secret: &str) -> Request<Body> {
    Request::options(format!("/calls/goto/webhook/{secret}"))
        .body(Body::empty())
        .unwrap()
}

#[test]
fn the_public_port_serves_the_goto_webhook_and_the_private_port_does_not() {
    with_env(&CALLS_ENV, || async {
        let (hub, _ctx) = start_hub();

        let mut right = StatusCode::NOT_FOUND;
        for _ in 0..100 {
            right = support::send(&hub.public(), goto_check("a-long-secret"))
                .await
                .0;
            if right == StatusCode::OK {
                break;
            }
            tokio::time::sleep(Duration::from_millis(50)).await;
        }
        assert_eq!(right, StatusCode::OK);
        let (wrong, _) = support::send(&hub.public(), goto_check("another")).await;
        assert_eq!(wrong, StatusCode::NOT_FOUND);
        let (private, _) = support::send(&hub.private(), goto_check("a-long-secret")).await;
        assert_eq!(private, StatusCode::NOT_FOUND);
    });
}

const GLUE_ENV: [(&str, &str); 8] = [
    ("OPENWEBUI_HUB_URL", "http://open-webui.invalid:8080"),
    ("OPENWEBUI_HUB_TOKEN", "sk-hub"),
    ("OPENWEBUI_GLUE_MODEL", "guest"),
    ("OPENWEBUI_GLUE_WEBSITE_INBOX", "5"),
    ("CHATWOOT_URL", "http://chatwoot.invalid"),
    ("CHATWOOT_ACCOUNT_ID", "1"),
    ("CHATWOOT_ADMIN_TOKEN", "admin"),
    ("CHATWOOT_BOT_TOKEN", "bot"),
];

fn bot_event() -> Request<Body> {
    // An event of an inbox that is not the Web chat: glue takes it in and answers 200.
    Request::post("/glue/chatwoot")
        .header("content-type", "application/json")
        .body(Body::from(
            json!({ "event": "message_created", "inbox": { "id": 9 } }).to_string(),
        ))
        .unwrap()
}

#[test]
fn the_private_port_serves_the_glue_route_and_the_public_port_does_not() {
    with_env(&GLUE_ENV, || async {
        let (hub, _ctx) = start_hub();

        let (status, _) = support::once_started(&hub.private(), bot_event).await;
        assert_eq!(status, StatusCode::OK);

        let (status, _) = support::send(&hub.public(), bot_event()).await;
        assert_eq!(status, StatusCode::NOT_FOUND);
    });
}

#[test]
fn without_the_hub_account_glue_is_off_and_names_the_variable() {
    let vars = &GLUE_ENV[2..];
    with_env(vars, || async {
        let (hub, _ctx) = start_hub();
        tokio::time::sleep(Duration::from_millis(200)).await;

        let (_, health) = get(&hub.private(), "/health").await;

        assert_eq!(
            health["features"]["glue"],
            json!({ "state": "off", "reason": "OPENWEBUI_HUB_URL is not set" })
        );
    });
}
