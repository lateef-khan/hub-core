mod support;

use std::time::Duration;

use open_webui::models::{ChatRef, ToolStarted};
use open_webui::{Error, OpenWebUiClient};
use serde_json::{Value, json};
use support::{After, FakeSocket, SOCKET_SID, TOKEN, client, fixture, json_reply};
use tokio::sync::mpsc::unbounded_channel;
use wiremock::matchers::{body_partial_json, header, method, path};
use wiremock::{Mock, MockServer};

const WAIT: Duration = Duration::from_secs(5);

/// Open WebUI with the saved chat `chat-1`, and a socket that replays `fixture_name`.
async fn open_webui(fixture_name: &str, after: After) -> (MockServer, FakeSocket, OpenWebUiClient) {
    let events: Vec<Value> = serde_json::from_str(&fixture(fixture_name)).unwrap();
    let socket = FakeSocket::start(events, after).await;
    let server = MockServer::start().await;
    Mock::given(method("GET"))
        .and(path("/api/v1/chats/chat-1"))
        .respond_with(json_reply(200, fixture("chat_after_one_turn")))
        .mount(&server)
        .await;
    Mock::given(method("POST"))
        .and(path("/api/v1/chats/chat-1"))
        .respond_with(json_reply(200, "{}"))
        .mount(&server)
        .await;
    Mock::given(method("POST"))
        .and(path("/api/chat/completions"))
        .and(header("authorization", format!("Bearer {TOKEN}").as_str()))
        .and(body_partial_json(json!({
            "model": "guest",
            "stream": true,
            "chat_id": "chat-1",
            "session_id": SOCKET_SID,
        })))
        .respond_with(socket.completion_responder())
        .mount(&server)
        .await;
    let client = client(&server).with_socket_base(socket.url.clone());
    (server, socket, client)
}

fn chat() -> ChatRef {
    ChatRef {
        id: "chat-1".into(),
    }
}

#[tokio::test]
async fn ask_returns_final_text_on_done() {
    let (_server, socket, client) = open_webui("socket_x100_console", After::StayOpen).await;

    let answer = client
        .completions()
        .ask(&chat(), "guest", "It's a 2021.", None, WAIT)
        .await
        .unwrap();

    assert_eq!(
        answer.text,
        "Yes. The 2021 X100 console is part P000123 and costs $100; it\u{2019}s in stock."
    );
    let received = socket.received.lock().unwrap().clone();
    assert_eq!(received[0], format!(r#"40{{"token":"{TOKEN}"}}"#));
    assert!(
        received.contains(&"3".to_owned()),
        "the client answers a ping with a pong"
    );
}

#[tokio::test]
async fn ask_reports_each_tool_once() {
    let (_server, _socket, client) = open_webui("socket_find_model_twice", After::StayOpen).await;
    let (progress, mut started) = unbounded_channel();

    client
        .completions()
        .ask(&chat(), "guest", "It's a 2021.", Some(progress), WAIT)
        .await
        .unwrap();

    let mut names = Vec::new();
    while let Ok(ToolStarted { name }) = started.try_recv() {
        names.push(name);
    }
    assert_eq!(names, ["dab_find_model", "dab_search_parts"]);
}

#[tokio::test]
async fn ask_without_text_uses_last_tool_output() {
    let (_server, _socket, client) = open_webui("socket_transfer_no_text", After::StayOpen).await;

    let answer = client
        .completions()
        .ask(&chat(), "guest", "Can I talk to a person?", None, WAIT)
        .await
        .unwrap();

    assert_eq!(
        answer.text,
        "The caller is put through to a person right after your answer. Tell them in one short sentence that you are connecting them now."
    );
}

#[tokio::test]
async fn ask_times_out() {
    let (_server, _socket, client) = open_webui("socket_no_done", After::StayOpen).await;

    let error = client
        .completions()
        .ask(
            &chat(),
            "guest",
            "It's a 2021.",
            None,
            Duration::from_millis(400),
        )
        .await
        .unwrap_err();

    assert!(matches!(error, Error::Timeout), "got {error:?}");
}

#[tokio::test]
async fn socket_drop_fails_the_ask() {
    let (_server, _socket, client) = open_webui("socket_no_done", After::Vanish).await;

    let error = client
        .completions()
        .ask(&chat(), "guest", "It's a 2021.", None, WAIT)
        .await
        .unwrap_err();

    assert!(matches!(error, Error::SocketClosed), "got {error:?}");
}
