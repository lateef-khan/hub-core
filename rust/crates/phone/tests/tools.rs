mod support;

use secrecy::SecretString;
use std::sync::Arc;

use axum::Router;
use axum::body::Body;
use axum::http::Request;
use chatwoot::ChatwootClient;
use phone::app::{App, AppOptions};
use phone::call::{ALREADY_ENDING, CALL_ENDS, CONNECTING, Call};
use phone::desk::DeskMessage;
use phone::phone_file::PhoneFile;
use phone::phone_system::PhoneSystem;
use phone::sip::OpenAiVoice;
use phone::tools;
use serde_json::{Value, json};
use support::{FakeAssistant, appends, line};
use tokio::sync::mpsc;
use tower::ServiceExt;
use url::Url;

struct World {
    router: Router,
    voice: support::Line,
    call: Arc<Call>,
    desk: mpsc::Receiver<DeskMessage>,
}

impl World {
    /// A program with one call, `k1`, whose chat is `chat-k1`.
    async fn start() -> Self {
        Self::start_with(support::departments("sip-refer")).await
    }

    /// The same, with the company's `voice/phone.yaml` as `phone`.
    async fn start_with(phone: PhoneFile) -> Self {
        Self::start_on(phone, None).await
    }

    /// The same, with `phone_system` as the phone system of mode `goto`.
    async fn start_on(phone: PhoneFile, phone_system: Option<Arc<dyn PhoneSystem>>) -> Self {
        let chatwoot = || {
            ChatwootClient::new(
                Url::parse("http://127.0.0.1:9").unwrap(),
                2,
                SecretString::from("x"),
                None,
            )
        };
        let app = App::new(
            FakeAssistant::default().with_chat("call:k1", "chat-k1"),
            Arc::new(OpenAiVoice::new(SecretString::from("sk"))),
            phone_system,
            chatwoot(),
            AppOptions {
                bot: chatwoot(),
                phone,
                phone_inbox: support::PHONE_INBOX,
                instructions: String::new(),
                greeting: String::new(),
                fallback_number: "+12015550100".into(),
                tracker: tokio_util::task::TaskTracker::new(),
            },
            "whsec_MfKQ9r8GKYqrTwjUPD8ILPZIo2LaLaSw",
        )
        .unwrap();
        let mut voice = line();
        let (desk_queue, desk) = mpsc::channel(support::QUEUE);
        let outbox = std::mem::replace(&mut voice.connection, line().connection).outbox;
        let call = Call::new(
            "k1".into(),
            outbox,
            desk_queue,
            Arc::new(support::FakeLeg::default()),
        );
        app.add_call(call.clone()).await;
        Self {
            router: tools::router(app),
            voice,
            call,
            desk,
        }
    }

    async fn tool(&self, chat_id: &str, name: &str, args: Value) -> Value {
        let response = self
            .router
            .clone()
            .oneshot(
                Request::post("/tool")
                    .header("content-type", "application/json")
                    .body(Body::from(
                        json!({ "chat_id": chat_id, "name": name, "args": args }).to_string(),
                    ))
                    .unwrap(),
            )
            .await
            .unwrap();
        assert_eq!(response.status(), 200);
        let bytes = axum::body::to_bytes(response.into_body(), usize::MAX)
            .await
            .unwrap();
        serde_json::from_slice::<Value>(&bytes).unwrap()["result"].clone()
    }

    fn sent(&mut self) -> Vec<Value> {
        let mut frames = Vec::new();
        while let Ok(frame) = self.voice.frames.try_recv() {
            frames.push(serde_json::from_str(&frame).unwrap());
        }
        frames
    }
}

#[tokio::test]
async fn plans_are_numbered_and_sent_to_the_voice_with_no_delegation() {
    let mut world = World::start().await;

    let first = world
        .tool("chat-k1", "plan", json!({ "text": "Ask for the model." }))
        .await;
    world
        .tool(
            "chat-k1",
            "plan",
            json!({ "text": "Then look up the part." }),
        )
        .await;

    assert_eq!(first, "The plan is sent to the voice.");
    assert_eq!(
        appends(&world.sent()),
        [
            (
                "session.thinking.append".to_owned(),
                None,
                "Plan 1. This replaces every earlier plan.\nAsk for the model.".to_owned()
            ),
            (
                "session.thinking.append".to_owned(),
                None,
                "Plan 2. This replaces every earlier plan.\nThen look up the part.".to_owned()
            ),
        ]
    );
}

#[tokio::test]
async fn a_chat_that_is_not_a_call_gets_a_plain_failure() {
    let world = World::start().await;

    let answer = world
        .tool("chat-other", "plan", json!({ "text": "x" }))
        .await;

    assert!(
        answer.as_str().unwrap().starts_with("The tool failed: "),
        "{answer}"
    );
}

#[tokio::test]
async fn an_unknown_tool_is_named() {
    let world = World::start().await;

    let answer = world.tool("chat-k1", "dial_mars", json!({})).await;

    assert_eq!(answer, "Unknown tool dial_mars.");
}

#[tokio::test]
async fn a_plan_with_no_text_says_so() {
    let world = World::start().await;

    let answer = world.tool("chat-k1", "plan", json!({})).await;

    assert_eq!(answer, "The tool failed: the plan text is missing");
}

// A plan text that is not text, or arguments that are not an object, reads as no text, and the
// answer says so.
#[tokio::test]
async fn a_plan_whose_text_is_not_text_says_so_in_the_answer() {
    let world = World::start().await;

    for args in [json!({ "text": 5 }), json!("Ask for the model.")] {
        let answer = world.tool("chat-k1", "plan", args).await;

        assert_eq!(answer, "The tool failed: the plan text is missing");
    }
}

#[tokio::test]
async fn an_extension_puts_the_call_through_and_posts_the_models_note_as_it_wrote_it() {
    let mut world = World::start().await;
    let note = "Handoff — phone\n\nWho: Dana, +12015550142\nWhat: The console is dead.\n";

    let answer = world
        .tool(
            "chat-k1",
            "transfer_to_staff",
            json!({ "extension": "1101", "note": note, "team": "Sales" }),
        )
        .await;

    assert_eq!(answer, CONNECTING);
    assert_eq!(
        world.desk.try_recv().unwrap(),
        DeskMessage::Transfer {
            note: note.into(),
            team: Some("Sales".into())
        }
    );
    assert!(world.call.is_ending());
}

// Saturday: the code does not check the hours. The model checked the clock before it asked.
#[tokio::test]
async fn a_transfer_is_not_refused_for_the_hours() {
    let world = World::start().await;

    let answer = world
        .tool(
            "chat-k1",
            "transfer_to_staff",
            json!({ "extension": "1102", "note": "The belt slips." }),
        )
        .await;

    assert_eq!(answer, CONNECTING);
}

#[tokio::test]
async fn a_transfer_with_no_team_has_no_team() {
    let mut world = World::start().await;

    world
        .tool(
            "chat-k1",
            "transfer_to_staff",
            json!({ "extension": "2203", "note": "x" }),
        )
        .await;

    assert_eq!(
        world.desk.try_recv().unwrap(),
        DeskMessage::Transfer {
            note: "x".into(),
            team: None
        }
    );
}

#[tokio::test]
async fn a_number_outside_the_office_is_refused_and_nobody_is_put_through() {
    let mut world = World::start().await;

    for extension in [
        json!("+12015550100"),
        json!("12015550100"),
        json!("11"),
        json!("1101; 12015550100"),
        json!("sales"),
        json!(""),
        json!(null),
        json!(1101),
    ] {
        let answer = world
            .tool(
                "chat-k1",
                "transfer_to_staff",
                json!({ "extension": extension, "note": "x" }),
            )
            .await;

        assert!(
            answer
                .as_str()
                .unwrap()
                .starts_with("That is not an extension you may put a caller through to."),
            "{extension}: {answer}"
        );
    }
    assert!(world.desk.try_recv().is_err());
    assert!(!world.call.is_ending());
}

#[tokio::test]
async fn a_transfer_with_no_note_is_refused_and_nobody_is_put_through() {
    let mut world = World::start().await;

    for note in [json!(""), json!("  \n\t"), json!(null)] {
        let answer = world
            .tool(
                "chat-k1",
                "transfer_to_staff",
                json!({ "extension": "1101", "note": note }),
            )
            .await;

        assert_eq!(
            answer,
            "Nobody is put through: the private note is missing. Write the private note for staff as your documents' template says, then call transfer_to_staff again with it.",
            "{note}"
        );
    }

    assert!(world.desk.try_recv().is_err());
    assert!(!world.call.is_ending());
}

#[tokio::test]
async fn the_phone_file_sets_which_extensions_the_model_may_use() {
    let phone =
        support::phone_file("transfer: { mode: sip-refer, extension_pattern: '2[0-9]{3}' }\n");
    let world = World::start_with(phone).await;

    let refused = world
        .tool(
            "chat-k1",
            "transfer_to_staff",
            json!({ "extension": "1101", "note": "x" }),
        )
        .await;
    let allowed = world
        .tool(
            "chat-k1",
            "transfer_to_staff",
            json!({ "extension": "2201", "note": "x" }),
        )
        .await;

    assert!(
        refused
            .as_str()
            .unwrap()
            .starts_with("That is not an extension")
    );
    assert_eq!(allowed, CONNECTING);
}

// GoTo answers a transfer to an extension it does not have with success, and the caller is lost,
// so in mode `goto` the extension is checked against GoTo first.
#[tokio::test]
async fn in_goto_mode_an_extension_goto_does_not_have_is_refused() {
    let mut world = World::start_on(
        support::departments("goto"),
        Some(Arc::new(support::FakePhone::with_extensions(&["1101"]))),
    )
    .await;

    let refused = world
        .tool(
            "chat-k1",
            "transfer_to_staff",
            json!({ "extension": "1199", "note": "x" }),
        )
        .await;

    assert!(
        refused
            .as_str()
            .unwrap()
            .starts_with("The phone system has no extension 1199."),
        "{refused}"
    );
    assert!(world.desk.try_recv().is_err());
    assert!(!world.call.is_ending());

    let allowed = world
        .tool(
            "chat-k1",
            "transfer_to_staff",
            json!({ "extension": "1101", "note": "x" }),
        )
        .await;

    assert_eq!(allowed, CONNECTING);
}

#[tokio::test]
async fn a_second_ending_is_refused() {
    let world = World::start().await;

    let first = world.tool("chat-k1", "end_call", json!({})).await;
    let second = world
        .tool(
            "chat-k1",
            "transfer_to_staff",
            json!({ "extension": "1101", "note": "x" }),
        )
        .await;

    assert_eq!(first, CALL_ENDS);
    assert_eq!(second, ALREADY_ENDING);
}
