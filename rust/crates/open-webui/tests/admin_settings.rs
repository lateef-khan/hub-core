mod support;

use open_webui::models::RetrievalConfig;
use serde_json::{Value, json};
use support::{TOKEN, client, fixture, json_reply};
use wiremock::matchers::{body_json, header, method, path, query_param};
use wiremock::{Mock, MockServer};

fn bearer() -> String {
    format!("Bearer {TOKEN}")
}

async fn serve(server: &MockServer, get_path: &str, body: String) {
    Mock::given(method("GET"))
        .and(path(get_path))
        .and(header("authorization", bearer().as_str()))
        .respond_with(json_reply(200, body))
        .mount(server)
        .await;
}

async fn accept(server: &MockServer, post_path: &str, whole: Value) {
    Mock::given(method("POST"))
        .and(path(post_path))
        .and(header("authorization", bearer().as_str()))
        .and(body_json(whole))
        .respond_with(json_reply(200, "{}"))
        .expect(1)
        .mount(server)
        .await;
}

/// The recorded object with one field changed: what a round trip must post.
fn with(recorded: &str, field: &str, value: Value) -> Value {
    let mut object: Value = serde_json::from_str(recorded).unwrap();
    object[field] = value;
    object
}

#[tokio::test]
async fn the_admin_config_is_posted_back_whole_but_for_the_mfa_settings_with_only_the_memory_switch_changed()
 {
    let server = MockServer::start().await;
    let recorded = fixture("admin_config");
    serve(&server, "/api/v1/auths/admin/config", recorded.clone()).await;
    // Open WebUI v0.12.3 answered 403 "A human administrator session is required to change MFA
    // settings." to an API key that posted the three MFA fields its own GET had given, so they are
    // not posted.
    let mut expected = with(&recorded, "ENABLE_MEMORY_SYSTEM_CONTEXT", json!(false));
    for field in [
        "ENABLE_MFA",
        "MFA_ALLOW_OAUTH_BYPASS",
        "MFA_ALLOW_TRUSTED_HEADER_BYPASS",
    ] {
        expected.as_object_mut().unwrap().remove(field);
    }
    accept(&server, "/api/v1/auths/admin/config", expected).await;
    let settings = client(&server);

    let mut config = settings.admin_settings().admin_config().await.unwrap();
    assert!(config.enable_memory_system_context);
    config.enable_memory_system_context = false;
    settings
        .admin_settings()
        .set_admin_config(&config)
        .await
        .unwrap();
}

#[tokio::test]
async fn the_chats_config_is_posted_back_whole_with_only_compaction_changed() {
    let server = MockServer::start().await;
    let recorded = fixture("chats_config");
    serve(&server, "/api/v1/chats/config", recorded.clone()).await;
    accept(
        &server,
        "/api/v1/chats/config",
        with(&recorded, "ENABLE_CONTEXT_COMPACTION", json!(true)),
    )
    .await;
    let settings = client(&server);

    let mut config = settings.admin_settings().chats_config().await.unwrap();
    assert!(!config.enable_context_compaction);
    config.enable_context_compaction = true;
    settings
        .admin_settings()
        .set_chats_config(&config)
        .await
        .unwrap();
}

#[tokio::test]
async fn the_tasks_config_is_posted_back_whole_with_only_the_changed_fields_differing() {
    let server = MockServer::start().await;
    let recorded = fixture("tasks_config");
    serve(&server, "/api/v1/tasks/config", recorded.clone()).await;
    let mut expected = with(&recorded, "ENABLE_AUTOCOMPLETE_GENERATION", json!(false));
    expected["ENABLE_TAGS_GENERATION"] = json!(false);
    expected["ENABLE_RETRIEVAL_QUERY_GENERATION"] = json!(false);
    expected["ENABLE_FOLLOW_UP_GENERATION"] = json!(false);
    expected["TASK_MODEL_EXTERNAL"] = json!("small");
    accept(&server, "/api/v1/tasks/config/update", expected).await;
    let settings = client(&server);

    let mut config = settings.admin_settings().tasks_config().await.unwrap();
    assert!(config.enable_autocomplete_generation);
    assert!(config.enable_tags_generation);
    assert!(config.enable_retrieval_query_generation);
    assert!(config.enable_follow_up_generation);
    config.enable_autocomplete_generation = false;
    config.enable_tags_generation = false;
    config.enable_retrieval_query_generation = false;
    config.enable_follow_up_generation = false;
    config.task_model_external = Some("small".into());
    settings
        .admin_settings()
        .set_tasks_config(&config)
        .await
        .unwrap();
}

#[tokio::test]
async fn the_retrieval_update_sends_only_the_fields_that_are_set() {
    let server = MockServer::start().await;
    accept(
        &server,
        "/api/v1/retrieval/config/update",
        json!({
            "TEXT_SPLITTER": "token", "CHUNK_SIZE": 2000, "CHUNK_OVERLAP": 200, "TOP_K": 15,
            "BYPASS_EMBEDDING_AND_RETRIEVAL": true,
        }),
    )
    .await;

    client(&server)
        .admin_settings()
        .update_retrieval_config(&RetrievalConfig {
            text_splitter: Some("token".into()),
            chunk_size: Some(2000),
            chunk_overlap: Some(200),
            top_k: Some(15),
            bypass_embedding_and_retrieval: Some(true),
        })
        .await
        .unwrap();
}

#[tokio::test]
async fn the_retrieval_config_is_read_from_the_fields_it_shares_with_the_rest() {
    let server = MockServer::start().await;
    // The first answer of Open WebUI v0.12.3, cut to a few of its many fields.
    serve(
        &server,
        "/api/v1/retrieval/config",
        r#"{"BYPASS_EMBEDDING_AND_RETRIEVAL":false,"TEXT_SPLITTER":"","CHUNK_SIZE":1000,"CHUNK_OVERLAP":100,"TOP_K":3,"RAG_EMBEDDING_ENGINE":""}"#.into(),
    )
    .await;

    let config = client(&server)
        .admin_settings()
        .retrieval_config()
        .await
        .unwrap();

    assert_eq!(
        config,
        RetrievalConfig {
            text_splitter: Some(String::new()),
            chunk_size: Some(1000),
            chunk_overlap: Some(100),
            top_k: Some(3),
            bypass_embedding_and_retrieval: Some(false),
        }
    );
}

#[tokio::test]
async fn service_accounts_are_found_by_their_domain_page_by_page_and_deleted_by_id() {
    let server = MockServer::start().await;
    Mock::given(method("GET"))
        .and(path("/api/v1/users/"))
        .and(query_param("query", "@service.local"))
        .and(query_param("page", "1"))
        .respond_with(json_reply(
            200,
            // The query matches parts of names too, so a person named for the domain is listed.
            r#"{"users":[
                {"id":"u1","name":"webchat","email":"webchat@service.local","role":"user","group_ids":[]},
                {"id":"u2","name":"service.local fan","email":"fan@example.test","role":"user","group_ids":[]}
            ],"total":2}"#,
        ))
        .mount(&server)
        .await;
    Mock::given(method("GET"))
        .and(path("/api/v1/users/"))
        .and(query_param("page", "2"))
        .respond_with(json_reply(200, r#"{"users":[],"total":2}"#))
        .mount(&server)
        .await;
    Mock::given(method("DELETE"))
        .and(path("/api/v1/users/u1"))
        .respond_with(json_reply(200, "true"))
        .expect(1)
        .mount(&server)
        .await;
    let sdk = client(&server);

    let found = sdk.users().list_service_accounts().await.unwrap();
    assert_eq!(
        found
            .iter()
            .map(|user| user.email.as_str())
            .collect::<Vec<_>>(),
        ["webchat@service.local"]
    );
    sdk.users().delete(&found[0]).await.unwrap();
}
