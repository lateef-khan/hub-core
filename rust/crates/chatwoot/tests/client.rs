use std::collections::BTreeMap;

use chatwoot::models::{
    AttributeValue, Contact, Conversation, ConversationStatus, CustomAttributeModel, MessageType,
    NewContact, NewConversation, NewMessage, UiSettings, UserProfile,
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
                content_attributes: BTreeMap::new(),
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
async fn inbox_list_reads_the_payload() {
    let server = MockServer::start().await;
    Mock::given(method("GET"))
        .and(path("/api/v1/accounts/7/inboxes"))
        .and(header("api_access_token", "user-token"))
        .respond_with(json_reply(200, fixture("inboxes_listed")))
        .mount(&server)
        .await;

    let inboxes = client(&server).inboxes().list().await.unwrap();

    let read: Vec<_> = inboxes
        .iter()
        .map(|inbox| {
            (
                inbox.id,
                inbox.name.as_deref(),
                inbox.channel_type.as_deref(),
            )
        })
        .collect();
    assert_eq!(
        read,
        [
            (1, Some("Phone"), Some("Channel::Api")),
            (2, Some("Website"), Some("Channel::WebWidget")),
        ]
    );
    assert_eq!(
        inboxes[1].website_token.as_deref(),
        Some("8bWUu5ZbJKZ1Zx5Q3oF9hTvA")
    );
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
        profile.ui_settings.notification_tone.as_deref(),
        Some("ding")
    );
    assert_eq!(
        serde_json::Value::Object(profile.ui_settings.extra),
        json!({ "is_contact_sidebar_open": false })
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

    let settings = UiSettings {
        notification_tone: Some("ding".into()),
        enable_audio_alerts: Some("unassigned".into()),
        ..UiSettings::default()
    };

    client(&server)
        .acting_as(SecretString::from("user-4-token"))
        .profile()
        .update_ui_settings(&settings)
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
        Some(BTreeMap::from([(
            "linked".to_owned(),
            AttributeValue::Bool(true)
        )]))
    );
}

#[tokio::test]
async fn contact_custom_attributes_go_under_custom_attributes() {
    let server = MockServer::start().await;
    Mock::given(method("PATCH"))
        .and(path("/api/v1/accounts/7/contacts/20"))
        .and(body_json(
            json!({ "custom_attributes": { "probe_serial": "SN123" } }),
        ))
        .respond_with(json_reply(200, fixture("contact_updated")))
        .expect(1)
        .mount(&server)
        .await;

    let contact = client(&server)
        .contacts()
        .update_custom_attributes(
            20,
            BTreeMap::from([("probe_serial".into(), "SN123".into())]),
        )
        .await
        .unwrap();

    let attributes = contact.custom_attributes.unwrap();
    assert_eq!(attributes["probe_serial"].as_str(), Some("SN123"));
}

#[tokio::test]
async fn removing_a_user_from_the_account_sends_only_the_user_id() {
    let server = MockServer::start().await;
    Mock::given(method("DELETE"))
        .and(path("/platform/api/v1/accounts/7/account_users"))
        .and(header("api_access_token", "platform-token"))
        .and(body_json(json!({ "user_id": 4 })))
        .respond_with(ResponseTemplate::new(200))
        .expect(1)
        .mount(&server)
        .await;

    client(&server)
        .platform()
        .remove_from_account(4)
        .await
        .unwrap();
}

#[tokio::test]
async fn taking_the_bot_off_an_inbox_sends_a_null_bot() {
    let server = MockServer::start().await;
    Mock::given(method("POST"))
        .and(path("/api/v1/accounts/7/inboxes/1/set_agent_bot"))
        .and(body_json(json!({ "agent_bot": null })))
        .respond_with(ResponseTemplate::new(204))
        .expect(1)
        .mount(&server)
        .await;

    client(&server)
        .agent_bots()
        .set_for_inbox(1, None)
        .await
        .unwrap();
}

// Chatwoot replaces the whole map, so a setting read and written back must come out as it was.
#[test]
fn ui_settings_written_back_keep_every_setting_read() {
    let recorded: serde_json::Value = serde_json::from_str(&fixture("profile_new_user")).unwrap();
    let settings: UiSettings = serde_json::from_value(recorded["ui_settings"].clone()).unwrap();

    assert_eq!(
        serde_json::to_value(&settings).unwrap(),
        recorded["ui_settings"]
    );
}

#[test]
fn custom_attribute_values_read_each_kind() {
    let read: BTreeMap<String, AttributeValue> = serde_json::from_value(json!({
        "serial": "SN123", "visits": 3, "rating": 4.5, "linked": true, "note": null
    }))
    .unwrap();

    assert_eq!(read["serial"], AttributeValue::Text("SN123".into()));
    assert_eq!(read["visits"], AttributeValue::Integer(3));
    assert_eq!(read["rating"], AttributeValue::Float(4.5));
    assert_eq!(read["linked"].as_bool(), Some(true));
    assert_eq!(read["note"], AttributeValue::Null);
}

// Chatwoot keeps custom attributes as free JSON, so a list, an object or a very large number
// set through the API must read, and go back as it came.
#[test]
fn a_contact_with_list_and_object_attributes_reads_and_keeps_them() {
    let mut recorded: serde_json::Value =
        serde_json::from_str(&fixture("contact_updated")).unwrap();
    let attributes = json!({
        "probe_serial": "SN123",
        "tags": ["vip", 2, null],
        "address": { "city": "Springfield", "unit": { "floor": 3 }, "zip": null },
        "big": 18446744073709551615_u64
    });
    recorded["payload"]["custom_attributes"] = attributes.clone();

    let contact: Contact = serde_json::from_value(recorded["payload"].clone()).unwrap();

    let read = contact.custom_attributes.unwrap();
    assert_eq!(read["probe_serial"].as_str(), Some("SN123"));
    assert_eq!(read["big"], AttributeValue::Unsigned(u64::MAX));
    assert_eq!(serde_json::to_value(&read).unwrap(), attributes);
}

// Older Chatwoot kept the audio alert setting as a yes/no.
#[test]
fn a_profile_whose_audio_alert_setting_is_a_yes_no_or_null_still_reads() {
    for odd in [json!(false), json!(true), json!(null), json!(3)] {
        let mut recorded: serde_json::Value =
            serde_json::from_str(&fixture("profile_new_user")).unwrap();
        recorded["ui_settings"]["enable_audio_alerts"] = odd.clone();

        let profile: UserProfile = serde_json::from_value(recorded).unwrap();

        assert_eq!(profile.ui_settings.enable_audio_alerts, None, "{odd}");
        assert_eq!(
            profile.ui_settings.notification_tone.as_deref(),
            Some("ding")
        );
    }
}

#[test]
fn a_conversation_with_null_lists_reads_them_as_empty() {
    let mut recorded: serde_json::Value =
        serde_json::from_str(&fixture("conversation_shown")).unwrap();
    recorded["labels"] = json!(null);
    recorded["messages"] = json!(null);
    recorded["meta"]["sender"]["contact_inboxes"] = json!(null);

    let conversation: Conversation = serde_json::from_value(recorded).unwrap();

    assert!(conversation.labels.is_empty());
    assert!(conversation.messages.is_empty());
}
