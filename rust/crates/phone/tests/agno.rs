//! A phone line answered by an Agno agent: one session per call in the Hub's AgentOS, which
//! wiremock plays.

use std::collections::BTreeMap;
use std::time::Duration;

use agno::{AgnoClient, RunKey};
use phone::assistant::{AgnoAssistant, Assistant, ToolStarted};
use secrecy::SecretString;
use tokio::sync::mpsc;
use url::Url;
use wiremock::matchers::{method, path};
use wiremock::{Mock, MockServer, Request, ResponseTemplate};

/// RFC 8032 section 7.1, test 1: the secret key in PKCS#8 PEM.
const KEY_PEM: &str = "-----BEGIN PRIVATE KEY-----\nMC4CAQAwBQYDK2VwBCIEIJ1hsZ3v/VpguoRK9JLsLMREScVpezJpGXA7rAMcrn9g\n-----END PRIVATE KEY-----\n";

/// A run in Agno's SSE format that starts the tool `find_order` and answers.
const RUN: &str = "event: RunStarted\ndata: {\"event\":\"RunStarted\",\"agent_id\":\"phone-helper\",\"run_id\":\"run-7\"}\n\n\
event: ToolCallStarted\ndata: {\"event\":\"ToolCallStarted\",\"agent_id\":\"phone-helper\",\"run_id\":\"run-7\",\"tool\":{\"tool_call_id\":\"call_1\",\"tool_name\":\"find_order\",\"tool_args\":{}}}\n\n\
event: RunCompleted\ndata: {\"event\":\"RunCompleted\",\"agent_id\":\"phone-helper\",\"run_id\":\"run-7\",\"content\":\"Order 1001 shipped on Monday.\",\"content_type\":\"str\"}\n\n";

fn form(request: &Request) -> BTreeMap<String, String> {
    url::form_urlencoded::parse(&request.body)
        .into_owned()
        .collect()
}

fn assistant(agno: &MockServer) -> AgnoAssistant {
    let key = RunKey::from_pem(&SecretString::from(KEY_PEM)).unwrap();
    let client = AgnoClient::new(Url::parse(&agno.uri()).unwrap(), key);
    AgnoAssistant::new(client, "phone-helper", Duration::from_secs(5))
}

#[tokio::test]
async fn a_call_is_one_agno_session_with_the_callers_number_hidden_in_the_metadata() {
    let agno = MockServer::start().await;
    Mock::given(method("POST"))
        .and(path("/agents/phone-helper/runs"))
        .respond_with(ResponseTemplate::new(200).set_body_raw(RUN, "text/event-stream"))
        .mount(&agno)
        .await;
    Mock::given(method("DELETE"))
        .respond_with(ResponseTemplate::new(204))
        .mount(&agno)
        .await;
    let assistant = assistant(&agno);
    let (progress, mut tools) = mpsc::unbounded_channel();

    let session = assistant.open_session("call:k1").await.unwrap();
    let title = assistant.title_of(&session.id).await.unwrap();
    let variables = BTreeMap::from([("caller_number".to_owned(), "+12015550100".to_owned())]);
    let answer = assistant
        .ask_with_variables(
            &session,
            None,
            "Warm-up: the call has started.",
            &variables,
            progress,
        )
        .await
        .unwrap();
    assistant.close_session(&session).await.unwrap();

    assert_eq!(title, "call:k1");
    assert_eq!(answer.text, "Order 1001 shipped on Monday.");
    assert_eq!(answer.reply_id, "run-7");
    assert_eq!(
        tools.recv().await,
        Some(ToolStarted {
            name: "find_order".to_owned()
        })
    );
    assert_eq!(tools.recv().await, None);
    let requests = agno.received_requests().await.unwrap();
    let run = form(&requests[0]);
    assert_eq!(run["session_id"], session.id);
    assert_eq!(run["user_id"], "call:k1");
    assert_eq!(run["metadata"], r#"{"caller_number":"+12015550100"}"#);
    assert_eq!(requests[1].method.as_str(), "DELETE");
    assert_eq!(requests[1].url.path(), format!("/sessions/{}", session.id));
    assert!(assistant.title_of(&session.id).await.is_err());
    assert!(assistant.fallback_agents().is_empty());
}
