mod support;

use std::collections::BTreeMap;
use std::time::{Duration, SystemTime, UNIX_EPOCH};

use agno::Error;
use agno::models::{RunOptions, Session, ToolStarted};
use serde_json::json;
use support::{client, form, note_claims, sse};
use tokio::sync::mpsc;
use wiremock::matchers::{method, path, query_param};
use wiremock::{Mock, MockServer, ResponseTemplate};

const WAIT: Duration = Duration::from_secs(5);

fn session() -> Session {
    Session::resume("session-1", "chatwoot:12")
}

fn now() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap()
        .as_secs()
}

#[tokio::test]
async fn an_agent_run_streams_and_gives_the_completed_answer() {
    let server = MockServer::start().await;
    Mock::given(method("POST"))
        .and(path("/agents/helper/runs"))
        .respond_with(sse("agent_run"))
        .expect(1)
        .mount(&server)
        .await;
    let (progress, mut tools) = mpsc::unbounded_channel();

    let answer = client(&server)
        .agents()
        .run(
            "helper",
            &session(),
            "Where is order 1001?",
            RunOptions::default(),
            Some(progress),
            WAIT,
        )
        .await
        .unwrap();

    assert_eq!(answer.text, "Order 1001 shipped on Monday.");
    assert_eq!(answer.run_id, "run-1");
    let mut started = Vec::new();
    while let Ok(tool) = tools.try_recv() {
        started.push(tool);
    }
    assert_eq!(
        started,
        [
            ToolStarted {
                name: "find_order".to_owned()
            },
            ToolStarted {
                name: "track_parcel".to_owned()
            },
        ]
    );
}

#[tokio::test]
async fn a_run_posts_its_form_with_a_note_for_that_agent_only() {
    let server = MockServer::start().await;
    Mock::given(method("POST"))
        .and(path("/agents/helper/runs"))
        .respond_with(sse("agent_run"))
        .mount(&server)
        .await;
    let metadata = BTreeMap::from([("call_id".to_owned(), "c-7".to_owned())]);

    client(&server)
        .agents()
        .run(
            "helper",
            &session(),
            "Where is order 1001?",
            RunOptions {
                metadata: Some(&metadata),
            },
            None,
            WAIT,
        )
        .await
        .unwrap();

    let requests = server.received_requests().await.unwrap();
    let request = &requests[0];
    assert_eq!(
        request.headers["content-type"],
        "application/x-www-form-urlencoded"
    );
    let form = form(request);
    assert_eq!(form["message"], "Where is order 1001?");
    assert_eq!(form["stream"], "true");
    assert_eq!(form["session_id"], "session-1");
    assert_eq!(form["user_id"], "chatwoot:12");
    assert_eq!(
        serde_json::from_str::<serde_json::Value>(&form["metadata"]).unwrap(),
        json!({"call_id": "c-7"})
    );

    let claims = note_claims(request);
    assert_eq!(claims["sub"], "chatwoot:12");
    assert_eq!(claims["act"], json!({"sub": "helper"}));
    assert_eq!(claims["kind"], "program");
    assert_eq!(claims["aud"], "hub-agno");
    assert_eq!(claims["scopes"], json!(["agents:helper:run"]));
    let expires = claims["exp"].as_u64().unwrap();
    assert!(expires >= now() + 60 && expires <= now() + 5 + 60 + 2);
}

#[tokio::test]
async fn a_workflow_run_gives_the_workflows_answer_not_a_steps() {
    let server = MockServer::start().await;
    Mock::given(method("POST"))
        .and(path("/workflows/mail-drafter/runs"))
        .respond_with(sse("workflow_run"))
        .mount(&server)
        .await;

    let answer = client(&server)
        .workflows()
        .run(
            "mail-drafter",
            &session(),
            "Ana asks where order 1001 is.",
            RunOptions::default(),
            None,
            WAIT,
        )
        .await
        .unwrap();

    assert_eq!(answer.text, "Dear Ana, your order shipped.");
    assert_eq!(answer.run_id, "wf-run-1");
    let requests = server.received_requests().await.unwrap();
    assert_eq!(
        note_claims(&requests[0])["scopes"],
        json!(["workflows:mail-drafter:run"])
    );
}

#[tokio::test]
async fn a_refused_note_is_the_status_and_agnos_words() {
    let server = MockServer::start().await;
    Mock::given(method("POST"))
        .and(path("/agents/helper/runs"))
        .respond_with(
            ResponseTemplate::new(401)
                .set_body_raw(r#"{"detail":"Invalid token"}"#, "application/json"),
        )
        .mount(&server)
        .await;

    let error = client(&server)
        .agents()
        .run(
            "helper",
            &session(),
            "Hi",
            RunOptions::default(),
            None,
            WAIT,
        )
        .await
        .unwrap_err();

    assert!(
        matches!(&error, Error::Api { status: 401, body } if body.contains("Invalid token")),
        "{error:?}"
    );
}

#[tokio::test]
async fn a_paused_run_is_cancelled_in_its_session() {
    let server = MockServer::start().await;
    Mock::given(method("POST"))
        .and(path("/agents/helper/runs"))
        .respond_with(sse("agent_paused"))
        .mount(&server)
        .await;
    Mock::given(method("POST"))
        .and(path("/agents/helper/runs/run-1/cancel"))
        .and(query_param("session_id", "session-1"))
        .respond_with(ResponseTemplate::new(200).set_body_raw("{}", "application/json"))
        .expect(1)
        .mount(&server)
        .await;

    let error = client(&server)
        .agents()
        .run(
            "helper",
            &session(),
            "Refund it",
            RunOptions::default(),
            None,
            WAIT,
        )
        .await
        .unwrap_err();

    assert!(matches!(error, Error::Paused), "{error:?}");
    let requests = server.received_requests().await.unwrap();
    let cancel = note_claims(&requests[1]);
    assert_eq!(cancel["scopes"], json!(["agents:helper:run"]));
    assert_eq!(cancel["sub"], "chatwoot:12");
}

#[tokio::test]
async fn a_stream_that_ends_before_the_run_is_an_error() {
    let server = MockServer::start().await;
    Mock::given(method("POST"))
        .and(path("/agents/helper/runs"))
        .respond_with(sse("agent_cut_off"))
        .mount(&server)
        .await;

    let error = client(&server)
        .agents()
        .run(
            "helper",
            &session(),
            "Hi",
            RunOptions::default(),
            None,
            WAIT,
        )
        .await
        .unwrap_err();

    assert!(matches!(error, Error::StreamEnded), "{error:?}");
}

#[tokio::test]
async fn no_answer_within_the_wait_is_a_timeout() {
    let server = MockServer::start().await;
    Mock::given(method("POST"))
        .and(path("/agents/helper/runs"))
        .respond_with(sse("agent_run").set_delay(Duration::from_secs(2)))
        .mount(&server)
        .await;

    let error = client(&server)
        .agents()
        .run(
            "helper",
            &session(),
            "Hi",
            RunOptions::default(),
            None,
            Duration::from_millis(200),
        )
        .await
        .unwrap_err();

    assert!(matches!(error, Error::Timeout), "{error:?}");
}

#[tokio::test]
async fn a_cancel_names_the_run_and_its_session() {
    let server = MockServer::start().await;
    Mock::given(method("POST"))
        .and(path("/workflows/mail-drafter/runs/wf-run-1/cancel"))
        .and(query_param("session_id", "session-1"))
        .respond_with(ResponseTemplate::new(200).set_body_raw("{}", "application/json"))
        .expect(1)
        .mount(&server)
        .await;

    client(&server)
        .workflows()
        .cancel("mail-drafter", &session(), "wf-run-1")
        .await
        .unwrap();

    let requests = server.received_requests().await.unwrap();
    assert_eq!(
        note_claims(&requests[0])["scopes"],
        json!(["workflows:mail-drafter:run"])
    );
}
