use chatwoot::ChatwootClient;
use secrecy::SecretString;
use url::Url;
use wiremock::matchers::{method, path};
use wiremock::{Mock, MockServer, ResponseTemplate};

use super::find;
use super::utils::brief_text::LABEL;

fn fixture(name: &str) -> String {
    // An absolute path: the settings tests change the working folder while they run.
    std::fs::read_to_string(format!(
        "{}/tests/fixtures/{name}.json",
        env!("CARGO_MANIFEST_DIR")
    ))
    .unwrap()
}

async fn chatwoot(
    contacts: &str,
    conversations: &str,
    messages: Option<&str>,
) -> (MockServer, ChatwootClient) {
    let server = MockServer::start().await;
    let mount = |route: &'static str, body: String| {
        let server = &server;
        async move {
            Mock::given(method("GET"))
                .and(path(format!("/api/v1/accounts/2/{route}")))
                .respond_with(ResponseTemplate::new(200).set_body_raw(body, "application/json"))
                .mount(server)
                .await;
        }
    };
    mount("contacts/search", fixture(contacts)).await;
    mount("contacts/7/conversations", fixture(conversations)).await;
    if let Some(messages) = messages {
        mount("conversations/1/messages", fixture(messages)).await;
    }
    let client = ChatwootClient::new(
        Url::parse(&server.uri()).unwrap(),
        2,
        SecretString::from("staff"),
        None,
    );
    (server, client)
}

#[tokio::test]
async fn a_known_caller_gets_the_summary_of_the_last_handoff_note() {
    let (_server, client) = chatwoot(
        "phone_contacts_found",
        "contact_conversations",
        Some("handoff_messages"),
    )
    .await;

    let brief = find(&client, 1, "+12015550100").await.unwrap();

    assert_eq!(
        brief,
        Some(format!(
            "{LABEL}\n\nAsked why the x80 belt slips after a week. Wants a technician visit."
        ))
    );
}

#[tokio::test]
async fn a_public_message_that_looks_like_a_handoff_note_is_no_brief() {
    let (_server, client) = chatwoot(
        "phone_contacts_found",
        "contact_conversations",
        Some("handoff_messages_public"),
    )
    .await;

    assert_eq!(find(&client, 1, "+12015550100").await.unwrap(), None);
}

#[tokio::test]
async fn a_conversation_with_no_handoff_note_gives_no_brief() {
    let (_server, client) = chatwoot(
        "phone_contacts_found",
        "contact_conversations",
        Some("phone_conversation_messages"),
    )
    .await;

    assert_eq!(find(&client, 1, "+12015550100").await.unwrap(), None);
}

#[tokio::test]
async fn a_caller_staff_do_not_know_gives_no_brief() {
    let server = MockServer::start().await;
    Mock::given(method("GET"))
        .and(path("/api/v1/accounts/2/contacts/search"))
        .respond_with(
            ResponseTemplate::new(200).set_body_raw(r#"{"payload":[]}"#, "application/json"),
        )
        .mount(&server)
        .await;
    let client = ChatwootClient::new(
        Url::parse(&server.uri()).unwrap(),
        2,
        SecretString::from("staff"),
        None,
    );

    assert_eq!(find(&client, 1, "+12015550100").await.unwrap(), None);
}

#[tokio::test]
async fn a_conversation_in_another_inbox_is_not_the_callers_phone_thread() {
    let (_server, client) = chatwoot("phone_contacts_found", "contact_conversations", None).await;

    // The recorded conversation is in inbox 1.
    assert_eq!(find(&client, 9, "+12015550100").await.unwrap(), None);
}
