use std::sync::{Arc, Mutex};

use futures_util::{SinkExt, StreamExt};
use serde_json::Value;
use tokio::net::TcpListener;
use tokio::sync::mpsc::{UnboundedReceiver, UnboundedSender, unbounded_channel};
use tokio_tungstenite::accept_async;
use tokio_tungstenite::tungstenite::Message;
use url::Url;

use super::{After, SOCKET_SID, Trigger};

pub struct FakeSocket {
    pub url: Url,
    /// Every text frame the client sent.
    pub received: Arc<Mutex<Vec<String>>>,
    triggers: UnboundedSender<String>,
}

impl FakeSocket {
    /// Serves one connection. `events` come from a fixture, with `MESSAGE_ID` standing for the
    /// reply id the completion request carries.
    pub async fn start(events: Vec<Value>, after: After) -> Self {
        let listener = TcpListener::bind("127.0.0.1:0").await.unwrap();
        let url = Url::parse(&format!("http://{}", listener.local_addr().unwrap())).unwrap();
        let received = Arc::new(Mutex::new(Vec::new()));
        let (triggers, rx) = unbounded_channel();
        tokio::spawn(serve(listener, events, after, rx, received.clone()));
        Self {
            url,
            received,
            triggers,
        }
    }

    /// The completion mock: records nothing, tells the server which reply was asked for.
    pub fn completion_responder(&self) -> Trigger {
        Trigger(self.triggers.clone())
    }
}

async fn serve(
    listener: TcpListener,
    events: Vec<Value>,
    after: After,
    mut triggers: UnboundedReceiver<String>,
    received: Arc<Mutex<Vec<String>>>,
) {
    let (tcp, _) = listener.accept().await.unwrap();
    let mut ws = accept_async(tcp).await.unwrap();
    let open = r#"0{"sid":"lv_VI97HAXpY6yYWAAAC","upgrades":[],"pingInterval":25000,"pingTimeout":20000,"maxPayload":1000000}"#;
    ws.send(Message::text(open)).await.unwrap();
    loop {
        tokio::select! {
            frame = ws.next() => {
                let Some(Ok(Message::Text(text))) = frame else { return };
                let text = text.to_string();
                received.lock().unwrap().push(text.clone());
                if text.starts_with("40") {
                    ws.send(Message::text(format!(r#"40{{"sid":"{SOCKET_SID}"}}"#))).await.unwrap();
                    ws.send(Message::text("2")).await.unwrap();
                    // Wait for the pong, so a test can rely on it having been sent.
                    let Some(Ok(Message::Text(pong))) = ws.next().await else { return };
                    received.lock().unwrap().push(pong.to_string());
                }
            }
            message_id = triggers.recv() => {
                let Some(message_id) = message_id else { return };
                for event in &events {
                    let event = event.to_string().replace("MESSAGE_ID", &message_id);
                    ws.send(Message::text(format!(r#"42["events",{event}]"#))).await.unwrap();
                }
                if matches!(after, After::Vanish) {
                    return;
                }
            }
        }
    }
}
