//! An inbox answered by an Agno agent: the switch asks the Hub's AgentOS, which wiremock plays,
//! in one session per conversation.

use std::collections::BTreeMap;
use std::time::Duration;

use agno::{AgnoClient, RunKey};
use chat::assistant::{AgnoAssistant, Assistant, Assistants, OpenWebUiAssistant, SeedLine};
use hub_settings::Answerer;
use open_webui::OpenWebUiClient;
use secrecy::SecretString;
use url::Url;
use wiremock::matchers::{method, path};
use wiremock::{Mock, MockServer, Request, ResponseTemplate};

/// RFC 8032 section 7.1, test 1: the secret key in PKCS#8 PEM.
const KEY_PEM: &str = "-----BEGIN PRIVATE KEY-----\nMC4CAQAwBQYDK2VwBCIEIJ1hsZ3v/VpguoRK9JLsLMREScVpezJpGXA7rAMcrn9g\n-----END PRIVATE KEY-----\n";

/// A run in Agno's SSE format that answers `text`.
fn run_answering(text: &str) -> ResponseTemplate {
    let body = format!(
        "event: RunStarted\ndata: {{\"event\":\"RunStarted\",\"agent_id\":\"helper\",\"run_id\":\"run-1\"}}\n\n\
         event: RunCompleted\ndata: {{\"event\":\"RunCompleted\",\"agent_id\":\"helper\",\"run_id\":\"run-1\",\"content\":\"{text}\",\"content_type\":\"str\"}}\n\n"
    );
    ResponseTemplate::new(200).set_body_raw(body, "text/event-stream")
}

fn form(request: &Request) -> BTreeMap<String, String> {
    url::form_urlencoded::parse(&request.body)
        .into_owned()
        .collect()
}

fn helper() -> Answerer {
    Answerer::Agno {
        agent: "helper".to_owned(),
    }
}

fn assistants(agno: &MockServer, idle: Duration) -> Assistants {
    let key = RunKey::from_pem(&SecretString::from(KEY_PEM)).unwrap();
    let client = AgnoClient::new(Url::parse(&agno.uri()).unwrap(), key);
    let open_webui = OpenWebUiClient::new(
        Url::parse("http://open-webui.invalid").unwrap(),
        "sk-hub".to_owned().into(),
    );
    Assistants::new(
        OpenWebUiAssistant::new(open_webui, Duration::from_secs(5)),
        Some(AgnoAssistant::new(client, Duration::from_secs(5), idle)),
    )
}

#[tokio::test]
async fn a_conversation_is_one_agno_session_and_its_first_question_carries_what_was_said() {
    let agno = MockServer::start().await;
    Mock::given(method("POST"))
        .and(path("/agents/helper/runs"))
        .respond_with(run_answering("It ships on Monday."))
        .expect(2)
        .mount(&agno)
        .await;
    let assistants = assistants(&agno, Duration::from_secs(3600));

    assert_eq!(assistants.find_session(&helper(), 24).await.unwrap(), None);
    let seed = vec![
        SeedLine::Visitor("Do you have a console for the X100?".to_owned()),
        SeedLine::Team("Yes, the X100 console.".to_owned()),
    ];
    let session = assistants.start_session(&helper(), 24, seed).await.unwrap();
    let first = assistants
        .ask(&helper(), &session, "When does it ship?")
        .await
        .unwrap();
    let found = assistants.find_session(&helper(), 24).await.unwrap();
    assistants
        .ask(&helper(), &session, "Thanks.")
        .await
        .unwrap();

    assert_eq!(first, "It ships on Monday.");
    assert_eq!(found, Some(session.clone()));
    let runs: Vec<_> = agno
        .received_requests()
        .await
        .unwrap()
        .iter()
        .map(form)
        .collect();
    assert_eq!(runs[0]["session_id"], session.id);
    assert_eq!(runs[0]["user_id"], "chatwoot:24");
    assert_eq!(
        runs[0]["message"],
        "The conversation so far:\nVisitor: Do you have a console for the X100?\nUs: Yes, the X100 console.\n\nThe visitor's new message:\nWhen does it ship?"
    );
    assert_eq!(runs[1]["session_id"], session.id);
    assert_eq!(runs[1]["message"], "Thanks.");
}

#[tokio::test]
async fn the_tools_find_the_conversation_of_an_agno_session() {
    let agno = MockServer::start().await;
    let assistants = assistants(&agno, Duration::from_secs(3600));

    let session = assistants
        .start_session(&helper(), 24, Vec::new())
        .await
        .unwrap();

    assert_eq!(
        assistants.conversation_of(&session.id).await.unwrap(),
        Some(24)
    );
}

#[tokio::test]
async fn an_idle_session_is_deleted_in_agno_and_the_conversation_opens_a_new_one() {
    let agno = MockServer::start().await;
    Mock::given(method("DELETE"))
        .respond_with(ResponseTemplate::new(204))
        .mount(&agno)
        .await;
    let assistants = assistants(&agno, Duration::ZERO);

    let session = assistants
        .start_session(&helper(), 24, Vec::new())
        .await
        .unwrap();
    tokio::time::sleep(Duration::from_millis(5)).await;
    let found = assistants.find_session(&helper(), 24).await.unwrap();
    let mut deleted = Vec::new();
    for _ in 0..50 {
        deleted = agno.received_requests().await.unwrap();
        if !deleted.is_empty() {
            break;
        }
        tokio::time::sleep(Duration::from_millis(20)).await;
    }

    assert_eq!(found, None);
    assert_eq!(deleted.len(), 1);
    assert_eq!(deleted[0].url.path(), format!("/sessions/{}", session.id));
}
