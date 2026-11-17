//! The visitor side: webhooks in, answers out.

mod support;

use std::time::Duration;

use open_webui::Error;
use open_webui::models::SeedMessage;
use serde_json::json;
use support::{BOT_TOKEN, FakeAssistant, Reply, SHOP_INBOX, World, message_event};

fn visitor(conversation: u64, message: u64, content: &str) -> serde_json::Value {
    message_event(conversation, "pending", message, "incoming", content)
}

/// A visitor's message moved to another inbox the agent bot is in.
fn in_inbox(inbox: u64, mut event: serde_json::Value) -> serde_json::Value {
    event["inbox"]["id"] = json!(inbox);
    event["conversation"]["inbox_id"] = json!(inbox);
    event
}

async fn world_with_chat() -> World {
    let fake = FakeAssistant::default().with_chat("chatwoot:24", "chat-24");
    World::start(fake).await
}

fn contents(posted: &[(String, serde_json::Value)]) -> Vec<String> {
    posted
        .iter()
        .map(|(_, body)| body["content"].as_str().unwrap().to_owned())
        .collect()
}

#[tokio::test]
async fn answers_only_pending() {
    let world = world_with_chat().await;

    for event in [
        message_event(24, "open", 102, "incoming", "A person has this chat"),
        message_event(24, "resolved", 103, "incoming", "Closed chat"),
        message_event(24, "snoozed", 104, "incoming", "Snoozed chat"),
        message_event(24, "pending", 105, "outgoing", "Our own answer"),
        message_event(24, "pending", 106, "activity", "Assigned to a team"),
        message_event(24, "pending", 107, "incoming", "   "),
        // The staff chat inbox and the phone inbox.
        in_inbox(1, visitor(24, 108, "A staff chat line")),
        in_inbox(2, visitor(24, 109, "A caller's transcript line")),
        json!({ "event": "conversation_updated", "id": 24, "conversation": { "id": 24, "status": "pending" } }),
    ] {
        assert_eq!(world.webhook(event).await, 200);
    }
    assert_eq!(
        world
            .webhook(visitor(24, 101, "Do you have a console for the X100?"))
            .await,
        200
    );

    let posted = world.wait_for_messages(24, 1).await;
    // The same single answer is still the only one after the ignored events had time to run.
    tokio::time::sleep(Duration::from_millis(100)).await;
    let posted_after = world.posted_messages(24).await;
    assert_eq!(
        contents(&posted_after),
        ["answer to: Do you have a console for the X100?"]
    );
    assert_eq!(posted[0].0, BOT_TOKEN);
    assert_eq!(
        world.fake.asked(),
        [(
            "chat-24".to_owned(),
            "Do you have a console for the X100?".to_owned()
        )]
    );
}

#[tokio::test]
async fn each_chat_is_answered_by_the_model_of_its_inbox() {
    let fake = FakeAssistant::default()
        .with_chat("chatwoot:24", "chat-24")
        .with_chat("chatwoot:30", "chat-30");
    let world = World::start(fake).await;

    world.webhook(visitor(24, 101, "On the site")).await;
    world
        .webhook(in_inbox(SHOP_INBOX, visitor(30, 102, "In the shop")))
        .await;

    world.wait_for_messages(24, 1).await;
    world.wait_for_messages(30, 1).await;
    let mut asked: Vec<(String, String)> = world
        .fake
        .asked()
        .into_iter()
        .map(|(chat, _)| chat)
        .zip(world.fake.asked_models())
        .collect();
    asked.sort();
    assert_eq!(
        asked,
        [
            ("chat-24".to_owned(), "guest".to_owned()),
            ("chat-30".to_owned(), "shop-guest".to_owned()),
        ]
    );
}

#[tokio::test]
async fn the_answer_is_posted_as_an_outgoing_public_message_by_the_bot() {
    let world = world_with_chat().await;

    world.webhook(visitor(24, 101, "Hello")).await;

    let posted = world.wait_for_messages(24, 1).await;
    assert_eq!(posted[0].0, BOT_TOKEN);
    assert_eq!(
        posted[0].1,
        json!({ "content": "answer to: Hello", "message_type": "outgoing", "private": false })
    );
    // The dots go off after the answer is posted, so wait for that last call.
    let mut typing = Vec::new();
    for _ in 0..500 {
        typing = world
            .calls()
            .await
            .into_iter()
            .filter(|call| call.route.ends_with("toggle_typing_status"))
            .map(|call| call.body["typing_status"].as_str().unwrap().to_owned())
            .collect();
        if typing.len() >= 2 {
            break;
        }
        tokio::time::sleep(Duration::from_millis(10)).await;
    }
    assert_eq!(typing, ["on", "off"]);
}

#[tokio::test]
async fn same_webhook_twice_asks_once() {
    let world = world_with_chat().await;

    let (first, second) = tokio::join!(
        world.webhook(visitor(24, 101, "Hello")),
        world.webhook(visitor(24, 101, "Hello")),
    );
    assert_eq!((first, second), (200, 200));
    world.wait_for_messages(24, 1).await;
    tokio::time::sleep(Duration::from_millis(100)).await;

    assert_eq!(world.fake.asked().len(), 1);
    assert_eq!(world.posted_messages(24).await.len(), 1);
}

#[tokio::test]
async fn two_messages_answered_in_order() {
    let fake = FakeAssistant::default()
        .with_chat("chatwoot:24", "chat-24")
        .script(vec![
            Reply::slow("first answer", Duration::from_millis(150)),
            Reply::text("second answer"),
        ]);
    let world = World::start(fake).await;

    world.webhook(visitor(24, 101, "first question")).await;
    world.webhook(visitor(24, 102, "second question")).await;

    let posted = world.wait_for_messages(24, 2).await;
    assert_eq!(contents(&posted), ["first answer", "second answer"]);
    assert_eq!(
        world.fake.asked(),
        [
            ("chat-24".to_owned(), "first question".to_owned()),
            ("chat-24".to_owned(), "second question".to_owned()),
        ]
    );
    assert_eq!(world.fake.most_asks_at_once(), 1);
}

#[tokio::test]
async fn conversations_do_not_wait_for_each_other() {
    let fake = FakeAssistant::default()
        .with_chat("chatwoot:24", "chat-24")
        .with_chat("chatwoot:31", "chat-31")
        .script(vec![Reply::slow("slow one", Duration::from_millis(400))]);
    let world = World::start(fake).await;

    world.webhook(visitor(24, 101, "slow question")).await;
    world.webhook(visitor(31, 201, "quick question")).await;

    let quick = world.wait_for_messages(31, 1).await;
    assert_eq!(contents(&quick), ["answer to: quick question"]);
    assert!(world.posted_messages(24).await.is_empty());
    world.wait_for_messages(24, 1).await;
}

#[tokio::test]
async fn new_chat_seeded_with_last_20() {
    let world = World::start(FakeAssistant::default()).await;
    let page: Vec<_> = (1..=20)
        .map(|n| {
            json!({
                "id": 200 + n,
                "content": format!("line {n}"),
                // The visitor wrote the odd lines and we wrote the even ones.
                "message_type": if n % 2 == 1 { 0 } else { 1 },
                "private": false,
                "conversation_id": 24,
                "created_at": 1_790_236_600 + n,
            })
        })
        .collect();
    world
        .mount(
            "GET",
            "conversations/24/messages",
            200,
            json!({ "payload": page }).to_string(),
        )
        .await;

    world.webhook(visitor(24, 221, "I am back")).await;

    world.wait_for_messages(24, 1).await;
    let created = world.fake.created();
    assert_eq!(created.len(), 1);
    assert_eq!(created[0].0, "chatwoot:24");
    let seed = &created[0].1;
    assert_eq!(seed.len(), 20);
    assert_eq!(seed[0], SeedMessage::user("line 1"));
    assert_eq!(seed[1], SeedMessage::assistant("line 2"));
    assert_eq!(seed[19], SeedMessage::assistant("line 20"));
    let read = world
        .calls()
        .await
        .into_iter()
        .find(|call| call.method == "GET" && call.route == "conversations/24/messages")
        .unwrap();
    assert_eq!(read.query, "before=221");
    assert_eq!(read.token, support::STAFF_TOKEN);
    assert_eq!(
        world.fake.asked(),
        [("chat-24".to_owned(), "I am back".to_owned())]
    );
}

#[tokio::test]
async fn an_existing_chat_is_asked_in_without_a_new_seed() {
    let world = world_with_chat().await;

    world.webhook(visitor(24, 101, "Hello again")).await;

    world.wait_for_messages(24, 1).await;
    assert!(world.fake.created().is_empty());
    assert_eq!(
        world.fake.asked(),
        [("chat-24".to_owned(), "Hello again".to_owned())]
    );
}

#[tokio::test]
async fn ask_failure_sends_sorry_text() {
    let fake = FakeAssistant::default()
        .with_chat("chatwoot:24", "chat-24")
        .script(vec![
            Reply::failing(Error::SocketClosed),
            Reply::failing(Error::Timeout),
            Reply::text("Back to normal."),
        ]);
    let world = World::start(fake).await;

    for (message, text) in [(101, "one"), (102, "two"), (103, "three")] {
        world.webhook(visitor(24, message, text)).await;
    }

    let posted = world.wait_for_messages(24, 3).await;
    let sorry = "Sorry, something went wrong on our side. Please try again.";
    assert_eq!(contents(&posted), [sorry, sorry, "Back to normal."]);
}

#[tokio::test]
async fn a_chatwoot_that_refuses_the_history_gets_the_visitor_the_sorry_text() {
    let world = World::start(FakeAssistant::default()).await;
    world
        .mount("GET", "conversations/24/messages", 500, "{}")
        .await;

    world.webhook(visitor(24, 101, "Hello")).await;

    let posted = world.wait_for_messages(24, 1).await;
    assert_eq!(
        contents(&posted),
        ["Sorry, something went wrong on our side. Please try again."]
    );
}
