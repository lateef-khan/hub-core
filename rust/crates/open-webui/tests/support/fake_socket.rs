use std::sync::{Arc, Mutex};
use std::time::Duration;

use futures_util::{SinkExt, StreamExt};
use serde_json::Value;
use tokio::net::TcpListener;
use tokio::sync::mpsc::{UnboundedReceiver, UnboundedSender, unbounded_channel};
use tokio_tungstenite::tungstenite::Message;
use tokio_tungstenite::{WebSocketStream, accept_async};
use url::Url;

use super::{After, FakeChat, JWT, SOCKET_SID, Trigger};

/// How a later connection waits before it replays the events, so the client has subscribed.
const REPLAY_AFTER: Duration = Duration::from_millis(200);

type Ws = WebSocketStream<tokio::net::TcpStream>;

/// Open WebUI's socket as v0.13.0 treats it: any token is taken, but only a sign-in token
/// (`JWT`) puts the connection in the user's room, and only a connection there is sent events.
/// `user-join` is answered with the user for a sign-in token and with nothing for any other.
pub struct FakeSocket {
    pub url: Url,
    /// Every text frame the client sent, over all connections.
    pub received: Arc<Mutex<Vec<String>>>,
    triggers: UnboundedSender<String>,
}

struct Serving {
    events: Vec<Value>,
    after: After,
    received: Arc<Mutex<Vec<String>>>,
    /// The reply id of the request that was made, once there is one.
    asked: Option<String>,
}

impl FakeSocket {
    /// Serves one connection at a time. `events` come from a fixture, with `MESSAGE_ID` standing
    /// for the reply id the completion request carries.
    pub async fn start(events: Vec<Value>, after: After) -> Self {
        let listener = TcpListener::bind("127.0.0.1:0").await.unwrap();
        let url = Url::parse(&format!("http://{}", listener.local_addr().unwrap())).unwrap();
        let received = Arc::new(Mutex::new(Vec::new()));
        let (triggers, rx) = unbounded_channel();
        let serving = Serving {
            events,
            after,
            received: received.clone(),
            asked: None,
        };
        tokio::spawn(serve(listener, serving, rx));
        Self {
            url,
            received,
            triggers,
        }
    }

    /// The completion mock: tells the server which reply was asked for.
    pub fn completion_responder(&self) -> Trigger {
        Trigger {
            socket: self.triggers.clone(),
            saved: None,
        }
    }

    /// Like [`Self::completion_responder`], and Open WebUI writes the finished reply `fields`
    /// into `chat` when the request comes.
    pub fn saving_completion_responder(&self, chat: &FakeChat, fields: Value) -> Trigger {
        Trigger {
            socket: self.triggers.clone(),
            saved: Some((chat.clone(), fields)),
        }
    }
}

async fn serve(
    listener: TcpListener,
    mut serving: Serving,
    mut triggers: UnboundedReceiver<String>,
) {
    let mut connection = 0;
    while let Ok((tcp, _)) = listener.accept().await {
        let Ok(ws) = accept_async(tcp).await else {
            continue;
        };
        if !connect(ws, connection, &mut serving, &mut triggers).await {
            return;
        }
        connection += 1;
    }
}

/// Serves one connection until it ends. False when the server is done.
async fn connect(
    mut ws: Ws,
    connection: usize,
    serving: &mut Serving,
    triggers: &mut UnboundedReceiver<String>,
) -> bool {
    let open = r#"0{"sid":"lv_VI97HAXpY6yYWAAAC","upgrades":[],"pingInterval":25000,"pingTimeout":20000,"maxPayload":1000000}"#;
    ws.send(Message::text(open)).await.unwrap();
    let mut joined = false;
    let mut replay = None;
    loop {
        tokio::select! {
            frame = ws.next() => {
                let Some(Ok(Message::Text(text))) = frame else { return true };
                let text = text.to_string();
                serving.received.lock().unwrap().push(text.clone());
                if let Some(token) = text.strip_prefix("40") {
                    joined = token.contains(JWT);
                    ws.send(Message::text(format!(r#"40{{"sid":"{SOCKET_SID}"}}"#))).await.unwrap();
                    ws.send(Message::text("2")).await.unwrap();
                } else if let Some(join) = text.strip_prefix("42") {
                    let id: String = join.chars().take_while(char::is_ascii_digit).collect();
                    joined = join.contains(JWT);
                    let answer = if joined { r#"[{"id":"u1","name":"hub"}]"# } else { "[]" };
                    ws.send(Message::text(format!("43{id}{answer}"))).await.unwrap();
                    if joined && connection > 0 && matches!(serving.after, After::VanishThenReplay) {
                        replay = Some(tokio::time::Instant::now() + REPLAY_AFTER);
                    }
                }
            }
            () = async {
                match replay {
                    Some(at) => tokio::time::sleep_until(at).await,
                    None => std::future::pending().await,
                }
            } => {
                replay = None;
                if let Some(id) = serving.asked.clone() {
                    send_events(&mut ws, &serving.events, &id).await;
                }
            }
            message_id = triggers.recv() => {
                let Some(message_id) = message_id else { return false };
                serving.asked = Some(message_id.clone());
                if !joined {
                    continue;
                }
                if connection == 0 && !matches!(serving.after, After::StayOpen) {
                    return true;
                }
                send_events(&mut ws, &serving.events, &message_id).await;
            }
        }
    }
}

async fn send_events(ws: &mut Ws, events: &[Value], message_id: &str) {
    for event in events {
        let event = event.to_string().replace("MESSAGE_ID", message_id);
        ws.send(Message::text(format!(r#"42["events",{event}]"#)))
            .await
            .unwrap();
    }
}
