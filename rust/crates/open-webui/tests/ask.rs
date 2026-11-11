mod support;

use std::collections::BTreeMap;
use std::time::Duration;

use open_webui::models::{AskOptions, ChatRef, Parent, ToolStarted};
use open_webui::{Error, OpenWebUiClient};
use serde_json::{Value, json};
use support::{
    After, EMAIL, FakeChat, FakeSocket, JWT, PASSWORD, SOCKET_SID, TOKEN, client, fixture,
    json_reply, signed_in_client,
};
use tokio::sync::mpsc::unbounded_channel;
use wiremock::matchers::{body_partial_json, header, method, path};
use wiremock::{Mock, MockServer};

const WAIT: Duration = Duration::from_secs(5);

struct World {
    server: MockServer,
    socket: FakeSocket,
    client: OpenWebUiClient,
}

/// Open WebUI with the saved chat `chat-1`, and a socket that replays `fixture_name`. With
/// `finished`, Open WebUI also saves that finished reply into the chat when the request comes.
async fn open_webui(fixture_name: &str, after: After, finished: Option<Value>) -> World {
    let events: Vec<Value> = serde_json::from_str(&fixture(fixture_name)).unwrap();
    let socket = FakeSocket::start(events, after).await;
    let server = MockServer::start().await;
    let chat = FakeChat::new(&fixture("chat_after_one_turn"));
    Mock::given(path("/api/v1/chats/chat-1"))
        .respond_with(chat.clone())
        .mount(&server)
        .await;
    let completion = Mock::given(method("POST"))
        .and(path("/api/chat/completions"))
        .and(header("authorization", format!("Bearer {TOKEN}").as_str()))
        .and(body_partial_json(json!({
            "model": "guest",
            "stream": true,
            "chat_id": "chat-1",
            "session_id": SOCKET_SID,
        })));
    match finished {
        Some(fields) => completion.respond_with(socket.saving_completion_responder(&chat, fields)),
        None => completion.respond_with(socket.completion_responder()),
    }
    .mount(&server)
    .await;
    Mock::given(method("POST"))
        .and(path("/api/v1/auths/signin"))
        .and(body_partial_json(
            json!({ "email": EMAIL, "password": PASSWORD }),
        ))
        .respond_with(json_reply(200, json!({ "token": JWT }).to_string()))
        .with_priority(1)
        .mount(&server)
        .await;
    Mock::given(method("POST"))
        .and(path("/api/v1/auths/signin"))
        .respond_with(json_reply(
            400,
            r#"{"detail":"The email or password provided is incorrect."}"#,
        ))
        .mount(&server)
        .await;
    let client = signed_in_client(&server, socket.url.clone());
    World {
        server,
        socket,
        client,
    }
}

/// The finished reply Open WebUI v0.12.3 saved after a tool call (recorded): text, output
/// items and `done`.
fn recorded_reply() -> Value {
    let record: Value = serde_json::from_str(&fixture("saved_chat_tool_answer")).unwrap();
    let reply = record["chat"]["history"]["messages"]
        .as_object()
        .unwrap()
        .values()
        .find(|message| message["role"] == "assistant")
        .unwrap();
    json!({ "content": reply["content"], "output": reply["output"] })
}

const RECORDED_ANSWER: &str = "TOOL SAID {\n  \"result\": \"the bin for bolts is B-17\"\n}";

fn chat() -> ChatRef {
    ChatRef {
        id: "chat-1".into(),
    }
}

async fn signins(server: &MockServer) -> usize {
    server
        .received_requests()
        .await
        .unwrap()
        .iter()
        .filter(|request| request.url.path() == "/api/v1/auths/signin")
        .count()
}

#[tokio::test]
async fn ask_returns_final_text_on_done() {
    let world = open_webui("socket_x100_console", After::StayOpen, None).await;

    let answer = world
        .client
        .completions()
        .ask(&chat(), "guest", "It's a 2021.", None, WAIT)
        .await
        .unwrap();

    assert_eq!(
        answer.text,
        "Yes. The 2021 X100 console is part P000123 and costs $100; it\u{2019}s in stock."
    );
    // The socket presents the sign-in token and joins the room with it; the API key is not sent.
    let received = world.socket.received.lock().unwrap().clone();
    assert_eq!(received[0], format!(r#"40{{"token":"{JWT}"}}"#));
    assert!(
        received.contains(&format!(
            r#"421["user-join",{{"auth":{{"token":"{JWT}"}}}}]"#
        )),
        "{received:?}"
    );
    assert!(received.iter().all(|frame| !frame.contains(TOKEN)));
    assert!(
        received.contains(&"3".to_owned()),
        "the client answers a ping with a pong"
    );
}

// W3C Trace Context, section 3.2: the example `traceparent` header.
const SPEC_TRACEPARENT: &str = "00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01";

#[tokio::test]
async fn ask_sends_the_callers_trace_context_so_open_webuis_trace_joins_it() {
    let world = open_webui("socket_x100_console", After::StayOpen, None).await;
    let client = world
        .client
        .clone()
        .with_trace_context(|| Some(SPEC_TRACEPARENT.to_owned()));

    client
        .completions()
        .ask(&chat(), "guest", "It's a 2021.", None, WAIT)
        .await
        .unwrap();

    let requests = world.server.received_requests().await.unwrap();
    let completion = requests
        .iter()
        .find(|request| request.url.path() == "/api/chat/completions")
        .unwrap();
    assert_eq!(
        completion.headers.get("traceparent").unwrap(),
        SPEC_TRACEPARENT
    );
}

// Open WebUI v0.13.0 pops `chat_variables` from the request body (`main.py`), saves them on the
// chat and hands them to the filters. A request without the key keeps the saved ones. The
// question goes under the parent named, and the answer names its reply.
#[tokio::test]
async fn ask_with_sends_the_chat_variables_and_the_parent_and_plain_ask_leaves_the_key_out() {
    let world = open_webui("socket_x100_console", After::StayOpen, None).await;
    let variables = BTreeMap::from([("caller_number".to_owned(), "+12015550142".to_owned())]);

    let options = AskOptions {
        parent: Parent::Root,
        chat_variables: Some(&variables),
    };

    let answer = world
        .client
        .completions()
        .ask_with(&chat(), "guest", "Warm-up.", options, None, WAIT)
        .await
        .unwrap();
    world
        .client
        .completions()
        .ask(&chat(), "guest", "It's a 2021.", None, WAIT)
        .await
        .unwrap();

    let requests = world.server.received_requests().await.unwrap();
    let bodies: Vec<Value> = requests
        .iter()
        .filter(|request| request.url.path() == "/api/chat/completions")
        .map(|request| serde_json::from_slice(&request.body).unwrap())
        .collect();
    assert_eq!(
        bodies[0]["chat_variables"],
        json!({ "caller_number": "+12015550142" })
    );
    assert_eq!(bodies[0]["user_message"]["parentId"], Value::Null);
    assert_eq!(bodies[0]["id"], json!(answer.reply_id));
    assert!(bodies[1].get("chat_variables").is_none());
}

#[tokio::test]
async fn ask_reports_each_tool_once() {
    let world = open_webui("socket_find_model_twice", After::StayOpen, None).await;
    let (progress, mut started) = unbounded_channel();

    world
        .client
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
    let world = open_webui("socket_transfer_no_text", After::StayOpen, None).await;

    let answer = world
        .client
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
    let world = open_webui("socket_no_done", After::StayOpen, None).await;

    let error = world
        .client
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

// Open WebUI answers a refused request with `chat:message:error` and nothing after it. The wait
// must end on it, long before the time it was given.
#[tokio::test]
async fn a_model_error_event_ends_the_ask_at_once_with_its_reason() {
    let world = open_webui("socket_model_error", After::StayOpen, None).await;

    let began = std::time::Instant::now();
    let error = world
        .client
        .completions()
        .ask(
            &chat(),
            "guest",
            "It's a 2021.",
            None,
            Duration::from_secs(30),
        )
        .await
        .unwrap_err();

    assert!(
        matches!(&error, Error::ModelFailed(reason)
            if reason == "Token rate limit exceeded, please try again later."),
        "got {error:?}"
    );
    assert!(began.elapsed() < Duration::from_secs(5));
}

// The error event was missed, but Open WebUI saved the error in the reply: the log names it.
#[tokio::test]
async fn a_timeout_reads_the_error_saved_in_the_reply() {
    let saved = json!({"error": {"content": "Token rate limit exceeded, please try again later."}});
    let world = open_webui("socket_no_done", After::StayOpen, Some(saved)).await;

    let error = world
        .client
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

    assert!(
        matches!(&error, Error::ModelFailed(reason)
            if reason == "Token rate limit exceeded, please try again later."),
        "got {error:?}"
    );
}

// Open WebUI takes a socket that presents an API key and sends it nothing. The ask must say so
// at once, not wait for an answer that cannot come.
#[tokio::test]
async fn an_api_key_on_the_socket_is_a_loud_error() {
    let world = open_webui("socket_x100_console", After::StayOpen, None).await;
    let api_key_only = client(&world.server).with_socket_base(world.socket.url.clone());

    let error = api_key_only
        .completions()
        .ask(&chat(), "guest", "It's a 2021.", None, WAIT)
        .await
        .unwrap_err();

    assert!(
        matches!(&error, Error::Socket(why) if why.contains("sign-in token")),
        "got {error:?}"
    );
}

#[tokio::test]
async fn a_wrong_password_is_an_error_and_no_socket_is_opened() {
    let world = open_webui("socket_x100_console", After::StayOpen, None).await;
    let wrong = client(&world.server)
        .with_socket_base(world.socket.url.clone())
        .with_socket_login(EMAIL, "not-the-password".to_owned().into());

    let error = wrong.check_socket().await.unwrap_err();

    assert!(
        matches!(error, Error::Api { status: 400, .. }),
        "got {error:?}"
    );
    assert!(world.socket.received.lock().unwrap().is_empty());
}

// The socket drops after the request was made. The reply is saved in the chat by then.
#[tokio::test]
async fn a_dropped_socket_is_replaced_and_the_saved_reply_is_read() {
    let world = open_webui("socket_x100_console", After::Vanish, Some(recorded_reply())).await;

    let answer = world
        .client
        .completions()
        .ask(&chat(), "guest", "And in black?", None, WAIT)
        .await
        .unwrap();

    assert_eq!(answer.text, RECORDED_ANSWER);
    assert_eq!(
        signins(&world.server).await,
        2,
        "the socket signs in again, and the token is not kept"
    );
}

// The socket drops and the reply is not done yet: the new socket gets the done event.
#[tokio::test]
async fn a_dropped_socket_is_replaced_and_the_done_event_ends_the_ask() {
    let world = open_webui("socket_x100_console", After::VanishThenReplay, None).await;

    let answer = world
        .client
        .completions()
        .ask(&chat(), "guest", "It's a 2021.", None, WAIT)
        .await
        .unwrap();

    assert_eq!(
        answer.text,
        "Yes. The 2021 X100 console is part P000123 and costs $100; it\u{2019}s in stock."
    );
    assert_eq!(signins(&world.server).await, 2);
}
