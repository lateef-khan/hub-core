// tungstenite's handshake callback must return its large error type.
#![allow(clippy::result_large_err)]

use std::time::Duration;

use futures_util::{SinkExt, StreamExt};
use serde_json::{Value, json};
use sideband::live::{AppendKind, ClientEvent, LiveEvent, SessionConfig, connect};
use tokio::net::TcpListener;
use tokio_tungstenite::tungstenite::Message;

// A WebSocket server on this machine plays GPT-Live: it sends events and keeps what it gets.
#[tokio::test]
async fn frames_go_both_ways_over_the_socket_and_the_key_is_sent() {
    let listener = TcpListener::bind("127.0.0.1:0").await.unwrap();
    let url = format!(
        "ws://{}/v1/live/sessions/call_1/attach",
        listener.local_addr().unwrap()
    );
    let server = tokio::spawn(async move {
        let (stream, _) = listener.accept().await.unwrap();
        let mut key = String::new();
        let mut socket = tokio_tungstenite::accept_hdr_async(
            stream,
            |request: &tokio_tungstenite::tungstenite::handshake::server::Request, response| {
                key = request.headers()["authorization"]
                    .to_str()
                    .unwrap()
                    .to_owned();
                Ok(response)
            },
        )
        .await
        .unwrap();
        socket
            .send(Message::text(
                json!({ "type": "session.delegation.created", "delegation": { "id": "item_1" } })
                    .to_string(),
            ))
            .await
            .unwrap();
        // Audio is not read by the program.
        socket
            .send(Message::text(
                json!({ "type": "session.output_audio.delta" }).to_string(),
            ))
            .await
            .unwrap();
        let Message::Text(received) = socket.next().await.unwrap().unwrap() else {
            panic!("a text frame")
        };
        (key, received.to_string())
    });

    let mut connection = connect(&url, "sk-live").await.unwrap();
    let event = tokio::time::timeout(Duration::from_secs(5), connection.events.recv())
        .await
        .unwrap();
    connection
        .outbox
        .append(AppendKind::Commentary, Some("item_1"), "It is in stock.");
    let (key, received) = server.await.unwrap();

    assert_eq!(
        event,
        Some(LiveEvent::Delegation {
            id: "item_1".into()
        })
    );
    assert_eq!(key, "Bearer sk-live");
    let received: Value = serde_json::from_str(&received).unwrap();
    assert_eq!(
        received,
        json!({
            "type": "session.commentary.append",
            "delegation_id": "item_1",
            "content": "It is in stock.",
            "event_id": "c1",
        })
    );
}

#[tokio::test]
async fn the_events_end_when_the_socket_closes() {
    let listener = TcpListener::bind("127.0.0.1:0").await.unwrap();
    let url = format!("ws://{}/attach", listener.local_addr().unwrap());
    tokio::spawn(async move {
        let (stream, _) = listener.accept().await.unwrap();
        let mut socket = tokio_tungstenite::accept_async(stream).await.unwrap();
        socket.close(None).await.unwrap();
    });

    let mut connection = connect(&url, "sk-live").await.unwrap();

    let ended = tokio::time::timeout(Duration::from_secs(5), connection.events.recv())
        .await
        .unwrap();
    assert_eq!(ended, None);
}

#[tokio::test]
async fn event_ids_count_up_from_c1() {
    let (frames, mut sent) = tokio::sync::mpsc::unbounded_channel();
    let outbox = sideband::live::Outbox::new(frames);

    let first = outbox.append(AppendKind::Thinking, None, "a");
    let second = outbox.append(AppendKind::Commentary, None, "b");

    assert_eq!((first.as_str(), second.as_str()), ("c1", "c2"));
    let frame: Value = serde_json::from_str(&sent.recv().await.unwrap()).unwrap();
    assert_eq!(frame["type"], "session.thinking.append");
}

// The session start the scripted caller sent before its events were typed.
#[tokio::test]
async fn a_direct_session_starts_with_pcm_audio_and_client_delegation() {
    let (frames, mut sent) = tokio::sync::mpsc::unbounded_channel();
    let outbox = sideband::live::Outbox::new(frames);

    outbox.send(&ClientEvent::SessionStart {
        session: SessionConfig::direct("Be brief."),
    });

    let frame: Value = serde_json::from_str(&sent.recv().await.unwrap()).unwrap();
    assert_eq!(
        frame,
        json!({ "type": "session.start", "event_id": "c1", "session": {
            "model": "gpt-live-1",
            "instructions": "Be brief.",
            "audio": { "format": { "type": "audio/pcm", "rate": 24000 }, "output": { "voice": "marin" } },
            "delegation": { "type": "client" },
        }})
    );
}
