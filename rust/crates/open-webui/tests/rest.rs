mod support;

use secrecy::{ExposeSecret, SecretString};
use std::time::{Duration, SystemTime, UNIX_EPOCH};

use open_webui::Error;
use open_webui::models::{
    ApiType, ChatRef, ModelSpec, SeedMessage, TerminalConnection, ToolServerConnection, User,
};
use serde_json::{Value, json};
use support::{TOKEN, client, fixture, json_reply};
use wiremock::matchers::{body_json, body_partial_json, header, method, path, query_param};
use wiremock::{Mock, MockServer, ResponseTemplate};

fn not_found() -> ResponseTemplate {
    json_reply(
        401,
        r#"{"detail": "We could not find what you're looking for :/"}"#,
    )
}

async fn requests(server: &MockServer) -> Vec<(String, String)> {
    server
        .received_requests()
        .await
        .unwrap()
        .iter()
        .map(|request| (request.method.to_string(), request.url.path().to_owned()))
        .collect()
}

fn now() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap()
        .as_secs()
}

#[tokio::test]
async fn find_by_title_pages_through_the_chat_list_with_the_bearer_token() {
    let server = MockServer::start().await;
    Mock::given(method("GET"))
        .and(path("/api/v1/chats/"))
        .and(query_param("page", "1"))
        .and(header("authorization", format!("Bearer {TOKEN}").as_str()))
        .respond_with(json_reply(200, fixture("chat_list")))
        .mount(&server)
        .await;
    Mock::given(method("GET"))
        .and(path("/api/v1/chats/"))
        .and(query_param("page", "2"))
        .respond_with(json_reply(200, "[]"))
        .mount(&server)
        .await;

    let found = client(&server)
        .chats()
        .find_by_title("chatwoot:3")
        .await
        .unwrap();

    assert_eq!(
        found,
        Some(ChatRef {
            id: "chat-2".into()
        })
    );
}

#[tokio::test]
async fn create_sends_the_seed_as_a_message_chain_and_returns_the_new_id() {
    let server = MockServer::start().await;
    Mock::given(method("POST"))
        .and(path("/api/v1/chats/new"))
        .respond_with(json_reply(
            200,
            r#"{"id": "new-chat", "title": "chatwoot:7"}"#,
        ))
        .mount(&server)
        .await;

    let chat = client(&server)
        .chats()
        .create(
            "chatwoot:7",
            vec![
                SeedMessage::user("Hi"),
                SeedMessage::assistant("Hello, how can I help?"),
            ],
        )
        .await
        .unwrap();

    assert_eq!(chat.id, "new-chat");
    let sent: Value =
        serde_json::from_slice(&server.received_requests().await.unwrap()[0].body).unwrap();
    assert_eq!(sent["chat"]["title"], "chatwoot:7");
    assert_eq!(
        sent["chat"]["history"]["messages"]
            .as_object()
            .unwrap()
            .len(),
        2
    );
}

#[tokio::test]
async fn sweep_deletes_only_idle_chats_with_the_prefix() {
    let now = now();
    let list = json!([
        {"id": "idle-ours", "title": "chatwoot:1", "updated_at": now - 7200},
        {"id": "fresh-ours", "title": "chatwoot:2", "updated_at": now - 60},
        {"id": "idle-other", "title": "Weekly report", "updated_at": now - 7200},
    ]);
    let server = MockServer::start().await;
    Mock::given(method("GET"))
        .and(path("/api/v1/chats/"))
        .and(query_param("page", "1"))
        .respond_with(json_reply(200, list.to_string()))
        .mount(&server)
        .await;
    Mock::given(method("GET"))
        .and(path("/api/v1/chats/"))
        .and(query_param("page", "2"))
        .respond_with(json_reply(200, "[]"))
        .mount(&server)
        .await;
    Mock::given(method("DELETE"))
        .and(path("/api/v1/chats/idle-ours"))
        .respond_with(json_reply(200, "true"))
        .mount(&server)
        .await;

    let deleted = client(&server)
        .chats()
        .sweep("chatwoot:", Duration::from_secs(1800))
        .await
        .unwrap();

    assert_eq!(deleted, 1);
    let deletes: Vec<_> = requests(&server)
        .await
        .into_iter()
        .filter(|(method, _)| method == "DELETE")
        .collect();
    assert_eq!(
        deletes,
        [("DELETE".to_owned(), "/api/v1/chats/idle-ours".to_owned())]
    );
}

#[tokio::test]
async fn tool_servers_set_posts_the_connection_as_the_admin_settings_hold_it() {
    let server = MockServer::start().await;
    // The connection setup built for the public agent.
    Mock::given(method("POST"))
        .and(path("/api/v1/configs/tool_servers"))
        .and(body_json(json!({"TOOL_SERVER_CONNECTIONS": [{
            "url": "https://dab.example.test/mcp",
            "path": "",
            "type": "mcp",
            "auth_type": "none",
            "key": "",
            "headers": {"CF-Access-Client-Id": "dummy-id"},
            "info": {"id": "dab-guest", "name": "dab guest", "description": "dab tools of the guest agent"},
            "config": {
                "enable": true,
                "function_name_filter_list": "find_model,search_parts",
                "access_grants": [{"principal_type": "group", "principal_id": "g1", "permission": "read"}]
            }
        }]})))
        .respond_with(json_reply(200, "{}"))
        .expect(1)
        .mount(&server)
        .await;

    let mut connection = ToolServerConnection::mcp(
        "dab-guest",
        "dab guest",
        "dab tools of the guest agent",
        "https://dab.example.test/mcp",
    );
    connection
        .headers
        .insert("CF-Access-Client-Id".into(), SecretString::from("dummy-id"));
    connection.config.function_name_filter_list = vec!["find_model".into(), "search_parts".into()];
    connection.grant_read("g1");

    client(&server)
        .tool_servers()
        .set(vec![connection])
        .await
        .unwrap();
}

#[tokio::test]
async fn terminal_servers_read_null_as_none_and_set_posts_the_list() {
    let server = MockServer::start().await;
    // Open WebUI v0.12.3 answers null until a connection has been saved (Config.get has no default).
    Mock::given(method("GET"))
        .and(path("/api/v1/configs/terminal_servers"))
        .respond_with(json_reply(200, r#"{"TERMINAL_SERVER_CONNECTIONS": null}"#))
        .mount(&server)
        .await;
    Mock::given(method("POST"))
        .and(path("/api/v1/configs/terminal_servers"))
        .and(body_json(json!({"TERMINAL_SERVER_CONNECTIONS": [{
            "id": "hub-terminal", "name": "Hub terminal", "enabled": true,
            "url": "http://open-terminal:8000", "key": "k", "auth_type": "bearer",
            "config": {
                "access_grants": [{"principal_type": "group", "principal_id": "g1", "permission": "read"}]
            }
        }]})))
        .respond_with(json_reply(200, "{}"))
        .expect(1)
        .mount(&server)
        .await;

    let client = client(&server);
    let servers = client.terminal_servers();
    assert!(servers.list().await.unwrap().is_empty());
    let mut connection = TerminalConnection::bearer(
        "hub-terminal",
        "Hub terminal",
        "http://open-terminal:8000",
        SecretString::from("k"),
    );
    connection.grant_read("g1");
    servers.set(vec![connection]).await.unwrap();
}

// Open WebUI v0.12.3 keys `OPENAI_API_CONFIGS` by the connection's place in the list, as text, and
// older installs by its URL (routers/openai.py, get_openai_connection); a connection with no
// `api_type` uses chat completions.
#[tokio::test]
async fn openai_connections_read_the_api_type_of_each_connection() {
    let server = MockServer::start().await;
    Mock::given(method("GET"))
        .and(path("/openai/config"))
        .and(header("authorization", format!("Bearer {TOKEN}").as_str()))
        .respond_with(json_reply(200, fixture("openai_config")))
        .mount(&server)
        .await;

    let recorded = client(&server).openai_connections().list().await.unwrap();

    let types: Vec<_> = recorded.iter().map(|c| (c.index, c.api_type)).collect();
    assert_eq!(types, [(0, ApiType::Responses), (1, ApiType::Responses)]);
    assert_eq!(recorded[1].url, "https://opencode.ai/zen/go/v1");

    let other = MockServer::start().await;
    Mock::given(method("GET"))
        .and(path("/openai/config"))
        .respond_with(json_reply(
            200,
            r#"{"OPENAI_API_BASE_URLS": ["https://a.example.test/v1", "https://b.example.test/v1", "https://c.example.test/v1"],
                "OPENAI_API_KEYS": ["", "", ""],
                "OPENAI_API_CONFIGS": {"https://a.example.test/v1": {"api_type": "responses"}, "1": {"enable": true}}}"#,
        ))
        .mount(&other)
        .await;

    let found = client(&other).openai_connections().list().await.unwrap();

    let types: Vec<_> = found.iter().map(|c| c.api_type).collect();
    assert_eq!(
        types,
        [
            ApiType::Responses,
            ApiType::ChatCompletions,
            ApiType::ChatCompletions
        ]
    );
}

#[tokio::test]
async fn the_model_list_says_which_connection_each_model_comes_from() {
    let server = MockServer::start().await;
    Mock::given(method("GET"))
        .and(path("/api/models"))
        .respond_with(json_reply(200, fixture("provider_models")))
        .mount(&server)
        .await;

    let models = client(&server).models().list().await.unwrap();

    let rows: Vec<_> = models
        .iter()
        .map(|m| (m.id.as_str(), m.owned_by.as_deref(), m.url_idx))
        .collect();
    assert_eq!(
        rows,
        [
            ("gpt-6-luna", Some("openai"), Some(0)),
            ("muse-spark-1.3-contributor", Some("openai"), Some(1))
        ]
    );
}

#[tokio::test]
async fn group_upsert_makes_a_missing_group() {
    let server = MockServer::start().await;
    Mock::given(method("GET"))
        .and(path("/api/v1/groups/"))
        .respond_with(json_reply(200, r#"[{"id": "g0", "name": "AI-Staff"}]"#))
        .mount(&server)
        .await;
    Mock::given(method("POST"))
        .and(path("/api/v1/groups/create"))
        .and(body_json(json!({"name": "AI-Guest", "description": ""})))
        .respond_with(json_reply(200, r#"{"id": "g1", "name": "AI-Guest"}"#))
        .mount(&server)
        .await;

    let group = client(&server).groups().upsert("AI-Guest").await.unwrap();

    assert_eq!((group.id.as_str(), group.name.as_str()), ("g1", "AI-Guest"));
}

#[tokio::test]
async fn model_upsert_updates_a_record_that_exists_and_creates_one_that_does_not() {
    let server = MockServer::start().await;
    Mock::given(method("GET"))
        .and(path("/api/v1/models/model"))
        .and(query_param("id", "guest"))
        .respond_with(json_reply(
            200,
            r#"{"id": "guest", "name": "Guest", "meta": {}, "params": {}}"#,
        ))
        .mount(&server)
        .await;
    Mock::given(method("GET"))
        .and(path("/api/v1/models/model"))
        .and(query_param("id", "phone"))
        .respond_with(not_found())
        .mount(&server)
        .await;
    for route in ["/api/v1/models/model/update", "/api/v1/models/create"] {
        Mock::given(method("POST"))
            .and(path(route))
            .respond_with(json_reply(200, "{}"))
            .mount(&server)
            .await;
    }

    for id in ["guest", "phone"] {
        let spec = ModelSpec {
            id: id.into(),
            name: id.into(),
            tool_ids: vec![format!("server:mcp:dab-{id}")],
            ..ModelSpec::default()
        };
        client(&server).models().upsert(&spec).await.unwrap();
    }

    let posts: Vec<_> = requests(&server)
        .await
        .into_iter()
        .filter(|(method, _)| method == "POST")
        .map(|(_, path)| path)
        .collect();
    assert_eq!(
        posts,
        ["/api/v1/models/model/update", "/api/v1/models/create"]
    );
}

// `GET /api/v1/models/all` (an administrator's) answers every record, hidden or not.
#[tokio::test]
async fn model_record_ids_lists_every_saved_record() {
    let server = MockServer::start().await;
    Mock::given(method("GET"))
        .and(path("/api/v1/models/all"))
        .and(header("authorization", format!("Bearer {TOKEN}").as_str()))
        .respond_with(json_reply(
            200,
            r#"[{"id": "phone", "name": "Phone", "meta": {"hidden": false}},
                {"id": "phone-fallback-muse", "name": "Phone (fallback muse)", "meta": {"hidden": true}}]"#,
        ))
        .mount(&server)
        .await;

    let ids = client(&server).models().record_ids().await.unwrap();

    assert_eq!(ids, ["phone", "phone-fallback-muse"]);
}

// Open WebUI v0.13.0 `routers/models.py`: `POST /api/v1/models/model/delete` with `{"id": ...}`.
#[tokio::test]
async fn model_delete_posts_the_id_and_a_model_that_is_gone_is_fine() {
    let server = MockServer::start().await;
    Mock::given(method("POST"))
        .and(path("/api/v1/models/model/delete"))
        .and(header("authorization", format!("Bearer {TOKEN}").as_str()))
        .and(body_json(json!({"id": "phone-fallback-muse"})))
        .respond_with(json_reply(200, "true"))
        .mount(&server)
        .await;
    Mock::given(method("POST"))
        .and(path("/api/v1/models/model/delete"))
        .and(body_json(json!({"id": "gone"})))
        .respond_with(not_found())
        .mount(&server)
        .await;

    client(&server)
        .models()
        .delete("phone-fallback-muse")
        .await
        .unwrap();
    client(&server).models().delete("gone").await.unwrap();

    assert_eq!(requests(&server).await.len(), 2);
}

#[tokio::test]
async fn filter_upsert_turns_a_new_filter_on_and_global() {
    let server = MockServer::start().await;
    Mock::given(method("GET"))
        .and(path("/api/v1/functions/id/model_tools"))
        .respond_with(not_found())
        .mount(&server)
        .await;
    Mock::given(method("POST"))
        .and(path("/api/v1/functions/create"))
        .respond_with(json_reply(
            200,
            r#"{"id": "model_tools", "is_active": false, "is_global": false}"#,
        ))
        .mount(&server)
        .await;
    for route in [
        "/api/v1/functions/id/model_tools/toggle",
        "/api/v1/functions/id/model_tools/toggle/global",
    ] {
        Mock::given(method("POST"))
            .and(path(route))
            .respond_with(json_reply(200, "{}"))
            .mount(&server)
            .await;
    }

    client(&server)
        .functions()
        .upsert_filter(
            "model_tools",
            "\"\"\"\ntitle: Model tools on API calls\n\"\"\"\n",
            true,
        )
        .await
        .unwrap();

    let posts: Vec<_> = requests(&server)
        .await
        .into_iter()
        .filter(|(method, _)| method == "POST")
        .map(|(_, path)| path)
        .collect();
    assert_eq!(
        posts,
        [
            "/api/v1/functions/create",
            "/api/v1/functions/id/model_tools/toggle",
            "/api/v1/functions/id/model_tools/toggle/global",
        ]
    );
    let created: Value =
        serde_json::from_slice(&server.received_requests().await.unwrap()[1].body).unwrap();
    assert_eq!(created["name"], "Model tools on API calls");
}

#[tokio::test]
async fn api_key_is_made_as_the_service_account_itself() {
    let server = MockServer::start().await;
    Mock::given(method("POST"))
        .and(path("/api/v1/users/u1/update"))
        .and(header("authorization", format!("Bearer {TOKEN}").as_str()))
        .respond_with(json_reply(
            200,
            r#"{"id": "u1", "name": "webchat", "email": "webchat@service.local", "role": "user"}"#,
        ))
        .mount(&server)
        .await;
    Mock::given(method("POST"))
        .and(path("/api/v1/auths/signin"))
        .respond_with(json_reply(
            200,
            r#"{"token": "dummy-jwt", "token_type": "Bearer"}"#,
        ))
        .mount(&server)
        .await;
    Mock::given(method("GET"))
        .and(path("/api/v1/auths/api_key"))
        .and(header("authorization", "Bearer dummy-jwt"))
        .respond_with(json_reply(404, r#"{"detail": "API key not found"}"#))
        .mount(&server)
        .await;
    Mock::given(method("POST"))
        .and(path("/api/v1/auths/api_key"))
        .and(header("authorization", "Bearer dummy-jwt"))
        .respond_with(json_reply(200, r#"{"api_key": "sk-dummy"}"#))
        .mount(&server)
        .await;
    let user = User {
        id: "u1".into(),
        name: "webchat".into(),
        email: "webchat@service.local".into(),
        role: "user".into(),
        profile_image_url: None,
        group_ids: vec![],
    };

    let login = client(&server).auths().api_key(&user, None).await.unwrap();

    assert_eq!(login.api_key.expose_secret(), "sk-dummy");
    // The account got a new password, and the caller is given the one it signed in with.
    let requests = server.received_requests().await.unwrap();
    let set: Value = serde_json::from_slice(&requests[0].body).unwrap();
    let signed_in: Value = serde_json::from_slice(&requests[1].body).unwrap();
    assert_eq!(set["password"], signed_in["password"]);
    assert_eq!(
        login.password.expose_secret(),
        set["password"].as_str().unwrap()
    );
}

// A password that was stored by an earlier run is the account's: setup signs in with it and does
// not set a new one, or a program that signed in with it would be signed out.
#[tokio::test]
async fn a_stored_password_is_used_and_not_replaced() {
    let server = MockServer::start().await;
    Mock::given(method("POST"))
        .and(path("/api/v1/auths/signin"))
        .and(body_partial_json(
            json!({ "email": "webchat@service.local", "password": "stored-password" }),
        ))
        .respond_with(json_reply(200, r#"{"token": "dummy-jwt"}"#))
        .mount(&server)
        .await;
    Mock::given(method("GET"))
        .and(path("/api/v1/auths/api_key"))
        .and(header("authorization", "Bearer dummy-jwt"))
        .respond_with(json_reply(200, r#"{"api_key": "sk-owner"}"#))
        .mount(&server)
        .await;
    let user = User {
        id: "u1".into(),
        name: "webchat".into(),
        email: "webchat@service.local".into(),
        role: "user".into(),
        profile_image_url: None,
        group_ids: vec![],
    };
    let stored = SecretString::from("stored-password");

    let login = client(&server)
        .auths()
        .api_key(&user, Some(&stored))
        .await
        .unwrap();

    assert_eq!(login.api_key.expose_secret(), "sk-owner");
    assert_eq!(login.password.expose_secret(), "stored-password");
    let requests = server.received_requests().await.unwrap();
    assert_eq!(requests.len(), 2, "a sign-in and a key read, no update");
}

#[tokio::test]
async fn a_stored_password_that_does_not_sign_in_says_how_to_start_over() {
    let server = MockServer::start().await;
    Mock::given(method("POST"))
        .and(path("/api/v1/auths/signin"))
        .respond_with(json_reply(
            400,
            r#"{"detail":"The email or password provided is incorrect."}"#,
        ))
        .mount(&server)
        .await;
    let user = User {
        id: "u1".into(),
        name: "webchat".into(),
        email: "webchat@service.local".into(),
        role: "user".into(),
        profile_image_url: None,
        group_ids: vec![],
    };
    let stored = SecretString::from("old-password");

    let error = client(&server)
        .auths()
        .api_key(&user, Some(&stored))
        .await
        .unwrap_err();

    assert!(
        error.to_string().contains("remove it and run again"),
        "{error}"
    );
}

#[tokio::test]
async fn api_key_keeps_the_role_of_the_account() {
    let server = MockServer::start().await;
    Mock::given(method("POST"))
        .and(path("/api/v1/users/u2/update"))
        .respond_with(json_reply(
            200,
            r#"{"id": "u2", "name": "owner", "email": "owner@example.test", "role": "admin"}"#,
        ))
        .mount(&server)
        .await;
    Mock::given(method("POST"))
        .and(path("/api/v1/auths/signin"))
        .respond_with(json_reply(
            200,
            r#"{"token": "dummy-jwt", "token_type": "Bearer"}"#,
        ))
        .mount(&server)
        .await;
    Mock::given(method("GET"))
        .and(path("/api/v1/auths/api_key"))
        .respond_with(json_reply(200, r#"{"api_key": "sk-owner"}"#))
        .mount(&server)
        .await;
    let user = User {
        id: "u2".into(),
        name: "owner".into(),
        email: "owner@example.test".into(),
        role: "admin".into(),
        profile_image_url: None,
        group_ids: vec![],
    };

    client(&server).auths().api_key(&user, None).await.unwrap();

    let update: Value =
        serde_json::from_slice(&server.received_requests().await.unwrap()[0].body).unwrap();
    assert_eq!(update["role"], "admin");
}

#[tokio::test]
async fn service_account_with_another_role_is_set_back_to_user() {
    let server = MockServer::start().await;
    Mock::given(method("GET"))
        .and(path("/api/v1/users/"))
        .and(query_param("query", "webchat@service.local"))
        .respond_with(json_reply(
            200,
            r#"{"users": [{"id": "u1", "name": "webchat", "email": "webchat@service.local", "role": "pending"}], "total": 1}"#,
        ))
        .mount(&server)
        .await;
    Mock::given(method("POST"))
        .and(path("/api/v1/users/u1/update"))
        .respond_with(json_reply(
            200,
            r#"{"id": "u1", "name": "webchat", "email": "webchat@service.local", "role": "user"}"#,
        ))
        .expect(1)
        .mount(&server)
        .await;

    client(&server)
        .users()
        .upsert_service_account("webchat")
        .await
        .unwrap();

    let update: Value =
        serde_json::from_slice(&server.received_requests().await.unwrap()[1].body).unwrap();
    assert_eq!(update["role"], "user");
}

#[tokio::test]
async fn find_by_email_refuses_a_user_list_of_another_shape() {
    let server = MockServer::start().await;
    Mock::given(method("GET"))
        .and(path("/api/v1/users/"))
        .respond_with(json_reply(
            200,
            r#"[{"id": "u1", "name": "webchat", "email": "webchat@service.local", "role": "user"}]"#,
        ))
        .mount(&server)
        .await;

    let found = client(&server)
        .users()
        .find_by_email("webchat@service.local")
        .await;

    assert!(matches!(found, Err(Error::Unexpected(_))));
}

#[tokio::test]
async fn chat_list_that_never_ends_is_an_error() {
    let server = MockServer::start().await;
    Mock::given(method("GET"))
        .and(path("/api/v1/chats/"))
        .respond_with(json_reply(200, fixture("chat_list")))
        .mount(&server)
        .await;

    let found = client(&server).chats().list_titled("chatwoot:").await;

    assert!(matches!(found, Err(Error::TooManyPages(1000))));
}

#[tokio::test]
async fn model_upsert_writes_nothing_when_the_record_already_holds_the_spec() {
    let server = MockServer::start().await;
    Mock::given(method("GET"))
        .and(path("/api/v1/models/model"))
        .and(query_param("id", "guest"))
        .respond_with(json_reply(
            200,
            r#"{"id": "guest", "name": "Guest", "base_model_id": "base", "is_active": true,
                "meta": {"toolIds": ["server:mcp:dab-guest"]}, "params": {},
                "access_grants": [{"principal_type": "group", "principal_id": "g1", "permission": "read"}]}"#,
        ))
        .mount(&server)
        .await;
    let spec = ModelSpec {
        id: "guest".into(),
        name: "Guest".into(),
        base_model_id: Some("base".into()),
        tool_ids: vec!["server:mcp:dab-guest".into()],
        read_group_ids: vec!["g1".into()],
        ..ModelSpec::default()
    };

    client(&server).models().upsert(&spec).await.unwrap();

    let methods: Vec<_> = requests(&server)
        .await
        .into_iter()
        .map(|(method, _)| method)
        .collect();
    assert_eq!(methods, ["GET"]);
}

#[tokio::test]
async fn tool_upsert_writes_nothing_when_code_and_grants_are_the_same() {
    let server = MockServer::start().await;
    Mock::given(method("GET"))
        .and(path("/api/v1/tools/id/phone_call"))
        .respond_with(json_reply(
            200,
            r#"{"id": "phone_call", "content": "class Tools: pass\n",
                "access_grants": [{"principal_type": "group", "principal_id": "g1", "permission": "read"}]}"#,
        ))
        .mount(&server)
        .await;

    client(&server)
        .functions()
        .upsert_tool_for_groups("phone_call", "class Tools: pass\n", &["g1".to_owned()])
        .await
        .unwrap();

    let methods: Vec<_> = requests(&server)
        .await
        .into_iter()
        .map(|(method, _)| method)
        .collect();
    assert_eq!(methods, ["GET"]);
}

// Open WebUI v0.13.0's `models/model/update` ignores `access_grants` (a create sets them), so a
// saved model whose readers differ gets a second call to the route made for them.
#[tokio::test]
async fn model_upsert_sets_other_readers_with_the_access_route() {
    let server = MockServer::start().await;
    Mock::given(method("GET"))
        .and(path("/api/v1/models/model"))
        .and(query_param("id", "guest"))
        .respond_with(json_reply(
            200,
            r#"{"id": "guest", "name": "Guest", "base_model_id": "base", "is_active": true,
                "meta": {}, "params": {},
                "access_grants": [{"principal_type": "group", "principal_id": "g1", "permission": "read"}]}"#,
        ))
        .mount(&server)
        .await;
    Mock::given(method("POST"))
        .and(path("/api/v1/models/model/update"))
        .respond_with(json_reply(200, "{}"))
        .expect(1)
        .mount(&server)
        .await;
    Mock::given(method("POST"))
        .and(path("/api/v1/models/model/access/update"))
        .and(body_json(json!({
            "id": "guest",
            "access_grants": [{"principal_type": "group", "principal_id": "g2", "permission": "read"}],
        })))
        .respond_with(json_reply(200, "{}"))
        .expect(1)
        .mount(&server)
        .await;
    let spec = ModelSpec {
        id: "guest".into(),
        name: "Guest".into(),
        base_model_id: Some("base".into()),
        read_group_ids: vec!["g2".into()],
        ..ModelSpec::default()
    };

    client(&server).models().upsert(&spec).await.unwrap();
}

#[tokio::test]
async fn model_upsert_leaves_the_access_route_alone_when_readers_are_the_same() {
    let server = MockServer::start().await;
    Mock::given(method("GET"))
        .and(path("/api/v1/models/model"))
        .and(query_param("id", "guest"))
        .respond_with(json_reply(
            200,
            r#"{"id": "guest", "name": "Old name", "is_active": true, "meta": {}, "params": {},
                "access_grants": [{"principal_type": "group", "principal_id": "g1", "permission": "read"}]}"#,
        ))
        .mount(&server)
        .await;
    Mock::given(method("POST"))
        .and(path("/api/v1/models/model/update"))
        .respond_with(json_reply(200, "{}"))
        .mount(&server)
        .await;
    let spec = ModelSpec {
        id: "guest".into(),
        name: "Guest".into(),
        read_group_ids: vec!["g1".into()],
        ..ModelSpec::default()
    };

    client(&server).models().upsert(&spec).await.unwrap();

    let posts: Vec<_> = requests(&server)
        .await
        .into_iter()
        .filter(|(method, _)| method == "POST")
        .map(|(_, path)| path)
        .collect();
    assert_eq!(posts, ["/api/v1/models/model/update"]);
}

#[tokio::test]
async fn tool_upsert_sets_other_readers_with_the_access_route() {
    let server = MockServer::start().await;
    Mock::given(method("GET"))
        .and(path("/api/v1/tools/id/phone_call"))
        .respond_with(json_reply(
            200,
            r#"{"id": "phone_call", "content": "class Tools: pass\n",
                "access_grants": [{"principal_type": "group", "principal_id": "g1", "permission": "read"}]}"#,
        ))
        .mount(&server)
        .await;
    Mock::given(method("POST"))
        .and(path("/api/v1/tools/id/phone_call/update"))
        .respond_with(json_reply(200, "{}"))
        .expect(1)
        .mount(&server)
        .await;
    Mock::given(method("POST"))
        .and(path("/api/v1/tools/id/phone_call/access/update"))
        .and(body_json(json!({
            "access_grants": [{"principal_type": "group", "principal_id": "g2", "permission": "read"}],
        })))
        .respond_with(json_reply(200, "{}"))
        .expect(1)
        .mount(&server)
        .await;

    client(&server)
        .functions()
        .upsert_tool_for_groups("phone_call", "class Tools: pass\n", &["g2".to_owned()])
        .await
        .unwrap();
}
