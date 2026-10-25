use chatwoot::models::{
    ConversationStatus, CustomAttributeModel, MessageType, NewContact, NewConversation, NewMessage,
};
use chatwoot::{ChatwootClient, Error};
use secrecy::SecretString;
use serde_json::json;
use url::Url;
use wiremock::matchers::{body_json, header, method, path, query_param};
use wiremock::{Mock, MockServer, ResponseTemplate};

const ACCOUNT: u64 = 7;

fn client(server: &MockServer) -> ChatwootClient {
    ChatwootClient::new(
        Url::parse(&server.uri()).unwrap(),
        ACCOUNT,
        SecretString::from("user-token"),
        Some(SecretString::from("platform-token")),
    )
}

fn fixture(name: &str) -> String {
    std::fs::read_to_string(format!("tests/fixtures/{name}.json")).unwrap()
}

fn json_reply(status: u16, body: String) -> ResponseTemplate {
    ResponseTemplate::new(status).set_body_raw(body, "application/json")
}

#[tokio::test]
async fn contact_search_reads_payload() {
    let server = MockServer::start().await;
    Mock::given(method("GET"))
        .and(path("/api/v1/accounts/7/contacts/search"))
        .and(query_param("q", "+12015550100"))
        .and(header("api_access_token", "user-token"))
        .respond_with(json_reply(200, fixture("phone_contacts_found")))
        .mount(&server)
        .await;

    let found = client(&server)
        .contacts()
        .search("+12015550100")
        .await
        .unwrap();

    assert_eq!(found.len(), 1);
    assert_eq!(found[0].id, 7);
    assert_eq!(found[0].phone_number.as_deref(), Some("+12015550100"));
    assert_eq!(
        found[0].contact_inboxes[0].source_id,
        "5f0c6c2e-0000-4000-8000-000000000007"
    );
}

#[tokio::test]
async fn api_error_keeps_status_and_body() {
    let server = MockServer::start().await;
    Mock::given(method("POST"))
        .and(path("/api/v1/accounts/7/contacts"))
        .respond_with(json_reply(422, fixture("contact_phone_taken")))
        .mount(&server)
        .await;

    let error = client(&server)
        .contacts()
        .create(&NewContact {
            name: "+12015550100".into(),
            phone_number: Some("+12015550100".into()),
            ..NewContact::default()
        })
        .await
        .unwrap_err();

    match error {
        Error::Api { status, body } => {
            assert_eq!(status, 422);
            assert_eq!(body, fixture("contact_phone_taken"));
        }
        other => panic!("expected Error::Api, got {other:?}"),
    }
}

#[tokio::test]
async fn conversation_create_sends_the_wire_body() {
    let server = MockServer::start().await;
    Mock::given(method("POST"))
        .and(path("/api/v1/accounts/7/conversations"))
        .and(body_json(json!({
            "source_id": "5f0c6c2e-0000-4000-8000-000000000007",
            "inbox_id": 1,
            "contact_id": 7,
            "status": "pending"
        })))
        .respond_with(json_reply(200, fixture("phone_conversation_created")))
        .mount(&server)
        .await;

    let made = client(&server)
        .conversations()
        .create(&NewConversation {
            source_id: "5f0c6c2e-0000-4000-8000-000000000007".into(),
            inbox_id: 1,
            contact_id: Some(7),
            status: Some(ConversationStatus::Pending),
        })
        .await
        .unwrap();

    assert_eq!(made.id, 31);
    assert_eq!(made.status, ConversationStatus::Pending);
}

#[tokio::test]
async fn private_note_sends_the_wire_body() {
    let server = MockServer::start().await;
    Mock::given(method("POST"))
        .and(path("/api/v1/accounts/7/conversations/31/messages"))
        .and(body_json(json!({
            "content": "Handoff",
            "message_type": "outgoing",
            "private": true
        })))
        .respond_with(json_reply(200, fixture("message_created")))
        .mount(&server)
        .await;

    let saved = client(&server)
        .messages()
        .create(
            31,
            &NewMessage {
                content: "Handoff".into(),
                message_type: MessageType::Outgoing,
                private: true,
                source_id: None,
            },
        )
        .await
        .unwrap();

    assert_eq!(saved.id, 1);
    assert_eq!(saved.message_type, MessageType::Outgoing);
    assert!(saved.private);
}

#[tokio::test]
async fn platform_calls_use_the_platform_token() {
    let server = MockServer::start().await;
    Mock::given(method("GET"))
        .and(path("/platform/api/v1/users/4/login"))
        .and(header("api_access_token", "platform-token"))
        .respond_with(json_reply(200, fixture("sso_link")))
        .mount(&server)
        .await;

    let link = client(&server).platform().login_link(4).await.unwrap();

    assert_eq!(
        link.as_str(),
        "http://desk.example.test:53000/app/login?email=test.person%40example.test&sso_auth_token=REDACTED"
    );
}

#[tokio::test]
async fn find_user_by_email_reads_the_agent_list_with_the_user_token() {
    let server = MockServer::start().await;
    Mock::given(method("GET"))
        .and(path("/api/v1/accounts/7/agents"))
        .and(header("api_access_token", "user-token"))
        .respond_with(json_reply(
            200,
            r#"[{"id": 3, "name": "Sam", "available_name": "Sam", "email": "sam@example.test", "role": "agent"},
                {"id": 4, "name": "Dana", "available_name": "Dana", "email": "dana@example.test", "role": "administrator"}]"#.to_string(),
        ))
        .mount(&server)
        .await;

    let user = client(&server)
        .platform()
        .find_user_by_email("Dana@example.test")
        .await
        .unwrap()
        .unwrap();

    assert_eq!(user.id, 4);
}

#[tokio::test]
async fn a_read_is_tried_again_after_a_server_error() {
    let server = MockServer::start().await;
    Mock::given(method("GET"))
        .and(path("/api/v1/accounts/7/teams"))
        .respond_with(ResponseTemplate::new(503))
        .up_to_n_times(1)
        .mount(&server)
        .await;
    Mock::given(method("GET"))
        .and(path("/api/v1/accounts/7/teams"))
        .respond_with(json_reply(200, fixture("teams")))
        .mount(&server)
        .await;

    let teams = client(&server).teams().list().await.unwrap();

    assert_eq!(teams[0].name.as_deref(), Some("probe repairs"));
}

#[tokio::test]
async fn conversation_reads_a_real_answer() {
    let server = MockServer::start().await;
    Mock::given(method("GET"))
        .and(path("/api/v1/accounts/7/conversations/18"))
        .respond_with(json_reply(200, fixture("conversation_shown")))
        .mount(&server)
        .await;

    let shown = client(&server).conversations().get(18).await.unwrap();

    assert_eq!(shown.status, ConversationStatus::Pending);
    assert_eq!(
        shown.meta.unwrap().sender.unwrap().name.as_deref(),
        Some("Probe Visitor")
    );
    assert_eq!(
        shown.messages[0].content.as_deref(),
        Some("Hi, this is Test Person from support.")
    );
}

#[tokio::test]
async fn contact_conversations_read_a_real_answer() {
    let server = MockServer::start().await;
    Mock::given(method("GET"))
        .and(path("/api/v1/accounts/7/contacts/1/conversations"))
        .respond_with(json_reply(200, fixture("contact_conversations")))
        .mount(&server)
        .await;

    let listed = client(&server).contacts().conversations(1).await.unwrap();

    assert_eq!(listed.len(), 1);
    assert_eq!(listed[0].status, ConversationStatus::Open);
    assert_eq!(
        listed[0]
            .meta
            .as_ref()
            .unwrap()
            .team
            .as_ref()
            .unwrap()
            .name
            .as_deref(),
        Some("service")
    );
}

#[tokio::test]
async fn messages_page_back_from_a_message_id() {
    let server = MockServer::start().await;
    Mock::given(method("GET"))
        .and(path("/api/v1/accounts/7/conversations/31/messages"))
        .and(query_param("before", "50"))
        .respond_with(json_reply(200, fixture("phone_conversation_messages")))
        .mount(&server)
        .await;

    let page = client(&server)
        .conversations()
        .messages(31, Some(50))
        .await
        .unwrap();

    assert_eq!(page.len(), 1);
    assert_eq!(page[0].message_type, MessageType::Outgoing);
    assert_eq!(
        page[0].sender.as_ref().unwrap().kind.as_deref(),
        Some("agent_bot")
    );
}

#[tokio::test]
async fn contact_attribute_definitions_are_asked_for_by_model_number() {
    let server = MockServer::start().await;
    Mock::given(method("GET"))
        .and(path("/api/v1/accounts/7/custom_attribute_definitions"))
        .and(query_param("attribute_model", "1"))
        .and(header("api_access_token", "user-token"))
        .respond_with(json_reply(200, fixture("contact_attribute_definitions")))
        .mount(&server)
        .await;

    let definitions = client(&server)
        .custom_attribute_definitions()
        .list(CustomAttributeModel::Contact)
        .await
        .unwrap();

    assert_eq!(definitions.len(), 1);
    assert_eq!(definitions[0].attribute_key, "probe_serial");
    assert_eq!(
        definitions[0].attribute_description.as_deref(),
        Some("The serial number on the frame")
    );
    assert_eq!(
        definitions[0].attribute_display_type.as_deref(),
        Some("text")
    );
}

#[tokio::test]
async fn profile_reads_the_ui_settings_of_the_acting_user() {
    let server = MockServer::start().await;
    Mock::given(method("GET"))
        .and(path("/api/v1/profile"))
        .and(header("api_access_token", "user-4-token"))
        .respond_with(json_reply(200, fixture("profile_new_user")))
        .mount(&server)
        .await;

    let profile = client(&server)
        .acting_as(SecretString::from("user-4-token"))
        .profile()
        .get()
        .await
        .unwrap();

    assert_eq!(profile.id, 4);
    assert_eq!(
        serde_json::Value::Object(profile.ui_settings),
        json!({ "is_contact_sidebar_open": false, "notification_tone": "ding" })
    );
}

#[tokio::test]
async fn profile_update_sends_the_whole_ui_settings_under_profile() {
    let server = MockServer::start().await;
    Mock::given(method("PUT"))
        .and(path("/api/v1/profile"))
        .and(header("api_access_token", "user-4-token"))
        .and(body_json(json!({
            "profile": { "ui_settings": { "notification_tone": "ding", "enable_audio_alerts": "unassigned" } }
        })))
        .respond_with(json_reply(200, fixture("profile_new_user")))
        .expect(1)
        .mount(&server)
        .await;

    let settings = json!({ "notification_tone": "ding", "enable_audio_alerts": "unassigned" });

    client(&server)
        .acting_as(SecretString::from("user-4-token"))
        .profile()
        .update_ui_settings(settings.as_object().unwrap())
        .await
        .unwrap();
}

#[tokio::test]
async fn agent_list_reads_custom_attributes() {
    let server = MockServer::start().await;
    Mock::given(method("GET"))
        .and(path("/api/v1/accounts/7/agents"))
        .respond_with(json_reply(
            200,
            r#"[{"id": 3, "name": "Sam", "email": "sam@example.test", "role": "agent", "custom_attributes": {"linked": true}},
                {"id": 4, "name": "Dana", "email": "dana@example.test", "role": "administrator"}]"#.to_string(),
        ))
        .mount(&server)
        .await;

    let agents = client(&server).account_users().list().await.unwrap();

    assert_eq!(
        agents[0].custom_attributes,
        json!({ "linked": true }).as_object().cloned()
    );
}
