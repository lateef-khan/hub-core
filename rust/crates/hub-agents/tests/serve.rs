mod support;

use std::sync::Arc;
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::{Duration, Instant};

use axum::body::Body;
use axum::http::{Request, StatusCode};
use hub_agents::hub::Hub;
use hub_agents::serve::Serve;
use hub_agents::settings::HubSettings;
use hub_host::HostContext;
use serde_json::json;
use support::{FakeChatwoot, get, once_started, with_env};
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
        let reasons: Vec<_> = ["chat", "phone", "kb", "calls", "desk"]
            .map(|feature| {
                let feature = &body["features"][feature];
                assert_eq!(feature["state"], "off");
                feature["reason"].as_str().unwrap().to_owned()
            })
            .into();
        assert_eq!(
            reasons,
            [
                "OPENWEBUI_HUB_URL is not set",
                "OPENWEBUI_HUB_URL is not set",
                "OPENWEBUI_KB_CONFIG is not set",
                "CHATWOOT_URL is not set",
                "OPENWEBUI_DESK_ERP_URL is not set",
            ]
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
store: { kind: qdrant, url: 'http://qdrant:6334', collection: cards, vector: dense }
provider: { kind: openai, model: text-embedding-3-small, dimensions: 1024 }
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

// With no setting at all the clock tool answers on the private port, and the public port does not
// have it.
#[test]
fn the_clock_tool_needs_no_settings_and_is_on_the_private_port_only() {
    let request = || {
        Request::post("/clock/open_now")
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "time_zone": "America/Chicago",
                    "week": { "mon": "09:00-17:00" },
                    "closed": [],
                    "now": "2026-11-30T16:00:00Z",
                })
                .to_string(),
            ))
            .unwrap()
    };
    with_env(&[], || async {
        let (hub, _ctx) = start_hub();

        let (status, answer) = once_started(&hub.private(), request).await;
        assert_eq!(status, StatusCode::OK);
        assert_eq!(answer["open"], true);
        assert_eq!(answer["now"], "Monday 10:00");

        let (status, _) = support::send(&hub.public(), request()).await;
        assert_eq!(status, StatusCode::NOT_FOUND);

        let (_, health) = get(&hub.private(), "/health").await;
        assert_eq!(health["features"]["clock"], json!({ "state": "running" }));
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

const DESK_ENV: [(&str, &str); 8] = [
    ("OPENWEBUI_DESK_ERP_URL", "https://erp.example.test"),
    ("OPENWEBUI_DESK_CLIENT_ID", "desk"),
    ("OPENWEBUI_DESK_CLIENT_SECRET", "s3cret"),
    ("OPENWEBUI_DESK_ROLE", "Desk Staff"),
    ("OPENWEBUI_DESK_PUBLIC_URL", "https://desk.example.test"),
    ("OPENWEBUI_DESK_ERP_API_KEY", "key"),
    ("OPENWEBUI_DESK_ERP_API_SECRET", "secret"),
    ("CHATWOOT_PLATFORM_TOKEN", "platform"),
];

/// The desk's settings, and a Chatwoot that has the inboxes of the inbox file.
fn desk_env(chatwoot: &FakeChatwoot) -> Vec<(&str, &str)> {
    let mut vars = chatwoot.env();
    vars.extend(DESK_ENV);
    vars
}

#[test]
fn the_public_port_serves_the_desk_sign_in_route_and_the_private_port_does_not() {
    let chatwoot = FakeChatwoot::start();
    with_env(&desk_env(&chatwoot), || async {
        let (hub, _ctx) = start_hub();
        let open = || Request::get("/desk/open").body(Body::empty()).unwrap();

        // The sign-in sends the browser on to the ERP. The route does not wait for the sweep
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

/// Asks for the desk's sign-in until it sends the browser on, for up to five seconds.
async fn desk_signs_in(hub: &Hub) -> bool {
    let open = || Request::get("/desk/open").body(Body::empty()).unwrap();
    for _ in 0..100 {
        let response = tower::ServiceExt::oneshot(hub.public(), open())
            .await
            .unwrap();
        if response.status() == StatusCode::FOUND {
            return true;
        }
        tokio::time::sleep(Duration::from_millis(50)).await;
    }
    false
}

#[test]
fn the_desk_starts_when_chatwoot_has_none_of_the_listed_inboxes_and_health_names_them() {
    let chatwoot = FakeChatwoot::with_inbox_file("WhatsApp\texisting\tstaff\n");
    with_env(&desk_env(&chatwoot), || async {
        let (hub, _ctx) = start_hub();

        assert!(
            desk_signs_in(&hub).await,
            "the desk sign-in answers in five seconds"
        );

        let (_, health) = get(&hub.private(), "/health").await;
        let desk = &health["features"]["desk"];
        assert_eq!(desk["state"], "running");
        let note = desk["note"].as_str().unwrap();
        assert!(note.contains("no inbox named 'WhatsApp'"), "{note}");
    });
}

#[test]
fn the_desk_starts_when_chatwoot_cannot_list_its_inboxes_and_health_names_the_error() {
    let chatwoot = FakeChatwoot::with_failing_inbox_list();
    with_env(&desk_env(&chatwoot), || async {
        let (hub, _ctx) = start_hub();

        assert!(
            desk_signs_in(&hub).await,
            "the desk sign-in answers in five seconds"
        );

        let (_, health) = get(&hub.private(), "/health").await;
        let desk = &health["features"]["desk"];
        assert_eq!(desk["state"], "running");
        let note = desk["note"].as_str().unwrap();
        assert!(
            note.contains("could not list the Chatwoot inboxes"),
            "{note}"
        );
    });
}

const CALLS_ENV: [(&str, &str); 5] = [
    ("OPENWEBUI_CALLS_WEBHOOK_SECRET", "a-long-secret"),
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
    let chatwoot = FakeChatwoot::start();
    let mut vars = chatwoot.env();
    vars.extend(CALLS_ENV);
    with_env(&vars, || async {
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

/// The hub's Open WebUI account at `url`, a stand-in that takes `support::PASSWORD`.
fn hub_account(url: &str) -> Vec<(&str, &str)> {
    vec![
        ("OPENWEBUI_HUB_URL", url),
        ("OPENWEBUI_HUB_TOKEN", "sk-hub"),
        ("OPENWEBUI_HUB_PASSWORD", support::PASSWORD),
    ]
}

fn bot_event() -> Request<Body> {
    // An event of an inbox that is not a chat: the chat feature takes it in and answers 200.
    Request::post("/chat/chatwoot")
        .header("content-type", "application/json")
        .body(Body::from(
            json!({ "event": "message_created", "inbox": { "id": 9 } }).to_string(),
        ))
        .unwrap()
}

#[test]
fn the_private_port_serves_the_chat_route_and_the_public_port_does_not() {
    let (_open_webui, url) = support::open_webui();
    let chatwoot = FakeChatwoot::start();
    let mut vars = hub_account(&url);
    vars.extend(chatwoot.env());
    with_env(&vars, || async {
        let (hub, _ctx) = start_hub();

        let (status, _) = support::once_started(&hub.private(), bot_event).await;
        assert_eq!(status, StatusCode::OK);

        let (status, _) = support::send(&hub.public(), bot_event()).await;
        assert_eq!(status, StatusCode::NOT_FOUND);
    });
}

#[test]
fn without_the_hub_account_the_chat_is_off_and_names_the_variable() {
    let chatwoot = FakeChatwoot::start();
    with_env(&chatwoot.env(), || async {
        let (hub, _ctx) = start_hub();
        tokio::time::sleep(Duration::from_millis(200)).await;

        let (_, health) = get(&hub.private(), "/health").await;

        assert_eq!(
            health["features"]["chat"],
            json!({ "state": "off", "reason": "OPENWEBUI_HUB_URL is not set" })
        );
    });
}

#[test]
fn without_the_hub_password_the_chat_is_off_and_names_the_variable() {
    let (_open_webui, url) = support::open_webui();
    let chatwoot = FakeChatwoot::start();
    let mut vars = hub_account(&url);
    vars.retain(|(name, _)| *name != "OPENWEBUI_HUB_PASSWORD");
    vars.extend(chatwoot.env());
    with_env(&vars, || async {
        let (hub, _ctx) = start_hub();
        tokio::time::sleep(Duration::from_millis(200)).await;

        let (_, health) = get(&hub.private(), "/health").await;

        assert_eq!(
            health["features"]["chat"],
            json!({ "state": "off", "reason": "OPENWEBUI_HUB_PASSWORD is not set" })
        );
    });
}

// Open WebUI takes a connection with any token and sends it nothing, so a wrong password would
// show only as answers that never come. The feature must not run, and /health must say why.
#[test]
fn a_wrong_hub_password_keeps_the_chat_from_starting_and_health_names_the_variable() {
    let (_open_webui, url) = support::open_webui();
    let chatwoot = FakeChatwoot::start();
    let mut vars = hub_account(&url);
    vars.retain(|(name, _)| *name != "OPENWEBUI_HUB_PASSWORD");
    vars.push(("OPENWEBUI_HUB_PASSWORD", "not-the-password"));
    vars.extend(chatwoot.env());
    with_env(&vars, || async {
        let (hub, _ctx) = start_hub();
        tokio::time::sleep(Duration::from_millis(500)).await;

        let (_, health) = get(&hub.private(), "/health").await;

        assert_ne!(health["features"]["chat"]["state"], "running");
        let reason = health["features"]["chat"]["reason"].as_str().unwrap();
        assert!(reason.contains("OPENWEBUI_HUB_PASSWORD"), "{reason}");
    });
}

const PHONE_ENV: [(&str, &str); 4] = [
    (
        "OPENWEBUI_PHONE_WEBHOOK_SECRET",
        "whsec_MfKQ9r8GKYqrTwjUPD8ILPZIo2LaLaSw",
    ),
    ("OPENWEBUI_PHONE_MODEL", "phone"),
    ("OPENWEBUI_PHONE_FALLBACK_NUMBER", "+12015550100"),
    ("OPENAI_API_KEY", "sk-openai"),
];

fn tool_call(path: &str) -> Request<Body> {
    Request::post(path)
        .header("content-type", "application/json")
        .body(Body::from(
            json!({ "chat_id": "chat-1", "name": "end_call", "args": {} }).to_string(),
        ))
        .unwrap()
}

#[test]
fn the_phone_webhook_is_public_and_the_tools_are_private() {
    let folder = tempfile::tempdir().unwrap();
    let write = |name: &str, text: &str| {
        let path = folder.path().join(name);
        std::fs::write(&path, text).unwrap();
        path.to_str().unwrap().to_owned()
    };
    let phone = write("phone.yaml", "transfer: { mode: sip-refer }\n");
    let instructions = write("instructions.md", "You answer the phone.");
    let greeting = write("greeting.txt", "Thanks for calling.");

    let (_open_webui, url) = support::open_webui();
    let chatwoot = FakeChatwoot::start();
    let mut vars = hub_account(&url);
    vars.extend(chatwoot.env());
    vars.extend(PHONE_ENV);
    vars.push(("OPENWEBUI_PHONE_FILE", phone.as_str()));
    vars.push(("OPENWEBUI_PHONE_INSTRUCTIONS_FILE", instructions.as_str()));
    vars.push(("OPENWEBUI_PHONE_GREETING_FILE", greeting.as_str()));
    with_env(&vars, || async {
        let (hub, _ctx) = start_hub();
        let unsigned = || {
            Request::post("/phone/webhook")
                .body(Body::from("{}"))
                .unwrap()
        };

        // An unsigned post is refused: the route is there and checks the signature.
        let mut webhook = StatusCode::NOT_FOUND;
        for _ in 0..100 {
            webhook = support::send(&hub.public(), unsigned()).await.0;
            if webhook != StatusCode::NOT_FOUND {
                break;
            }
            tokio::time::sleep(Duration::from_millis(50)).await;
        }
        assert_eq!(webhook, StatusCode::UNAUTHORIZED);
        let (private_webhook, _) = support::send(&hub.private(), unsigned()).await;
        assert_eq!(private_webhook, StatusCode::NOT_FOUND);

        // The tools have no password, so the public port must never answer them.
        for path in ["/phone/tool", "/chat/tool", "/chat/chatwoot"] {
            let (status, _) = support::send(&hub.public(), tool_call(path)).await;
            assert_eq!(status, StatusCode::NOT_FOUND, "{path} on the public port");
        }
        let (status, answer) = support::send(&hub.private(), tool_call("/phone/tool")).await;
        assert_eq!(status, StatusCode::OK);
        assert!(
            answer["result"]
                .as_str()
                .unwrap()
                .starts_with("The tool failed"),
            "{answer}"
        );
    });
}

#[test]
fn a_stop_waits_for_live_work_to_end() {
    with_env(&[], || async {
        let (hub, ctx) = start_hub();
        let (public, _) = listener().await;
        let (private, _) = listener().await;
        let ended = Arc::new(AtomicBool::new(false));
        // A phone call, or an answer being written, that ends 300 ms after the stop.
        ctx.tracker.spawn({
            let ended = ended.clone();
            async move {
                tokio::time::sleep(Duration::from_millis(300)).await;
                ended.store(true, Ordering::SeqCst);
            }
        });
        let serving = tokio::spawn(
            Serve::new(ctx.clone(), Duration::from_secs(10), public, private).run(hub),
        );

        ctx.shutdown.cancel();
        serving.await.unwrap().unwrap();

        assert!(ended.load(Ordering::SeqCst));
    });
}

#[test]
fn the_private_port_still_answers_while_live_work_drains() {
    with_env(&[], || async {
        let (hub, ctx) = start_hub();
        let (public, _) = listener().await;
        let (private, private_port) = listener().await;
        let (end_call, call_ended) = tokio::sync::oneshot::channel::<()>();
        // A phone call that is still on after the stop, and whose tools are on the private port.
        ctx.tracker.spawn(async move {
            let _ = call_ended.await;
        });
        let serving = tokio::spawn(
            Serve::new(ctx.clone(), Duration::from_secs(10), public, private).run(hub),
        );

        ctx.shutdown.cancel();
        tokio::time::sleep(Duration::from_millis(200)).await;
        let health = reqwest::get(format!("http://127.0.0.1:{private_port}/health"))
            .await
            .expect("the private port answers during the drain");
        assert_eq!(health.status(), 200);
        assert!(!serving.is_finished());

        end_call.send(()).unwrap();
        tokio::time::timeout(Duration::from_secs(5), serving)
            .await
            .expect("serve ends once the call ends")
            .unwrap()
            .unwrap();
    });
}

#[test]
fn live_work_that_outlasts_the_drain_is_cut() {
    with_env(&[], || async {
        let (hub, ctx) = start_hub();
        let (public, _) = listener().await;
        let (private, _) = listener().await;
        ctx.tracker.spawn(std::future::pending::<()>());
        let serving = tokio::spawn(
            Serve::new(ctx.clone(), Duration::from_millis(300), public, private).run(hub),
        );

        let stopped = Instant::now();
        ctx.shutdown.cancel();
        serving.await.unwrap().unwrap();

        let waited = stopped.elapsed();
        assert!(
            waited >= Duration::from_millis(300) && waited < Duration::from_secs(5),
            "{waited:?}"
        );
    });
}

#[test]
fn the_public_port_serves_the_sign_out_page_as_html() {
    let chatwoot = FakeChatwoot::start();
    with_env(&desk_env(&chatwoot), || async {
        let (hub, _ctx) = start_hub();
        let page = || {
            Request::get("/desk/sign-out-chat")
                .body(Body::empty())
                .unwrap()
        };

        // The page is public: whoever signs out has no password. It answers once the desk feature
        // has started, which is a few moments after the program does.
        let mut response = None;
        for _ in 0..100 {
            let answer = tower::ServiceExt::oneshot(hub.public(), page())
                .await
                .unwrap();
            if answer.status() == StatusCode::OK {
                response = Some(answer);
                break;
            }
            tokio::time::sleep(Duration::from_millis(50)).await;
        }
        let response = response.expect("the sign-out page answers in five seconds");
        assert_eq!(
            response.headers()["content-type"],
            "text/html; charset=utf-8"
        );
        assert_eq!(response.headers()["cache-control"], "no-store");
    });
}
