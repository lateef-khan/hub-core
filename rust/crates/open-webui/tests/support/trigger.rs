use serde_json::Value;
use tokio::sync::mpsc::UnboundedSender;
use wiremock::{Request, Respond, ResponseTemplate};

use super::{FakeChat, json_reply};

/// The completion mock: tells the socket server which reply was asked for. With `saved`, Open
/// WebUI also writes that finished reply into the saved chat, as it does whether or not anyone
/// listens on the socket. It answers a request that names a socket session at once, as Open WebUI
/// does, and refuses one that names none: the fake only stands in for the mode the SDK uses.
pub struct Trigger {
    pub(super) socket: UnboundedSender<String>,
    pub(super) saved: Option<(FakeChat, Value)>,
}

impl Respond for Trigger {
    fn respond(&self, request: &Request) -> ResponseTemplate {
        let body: Value = serde_json::from_slice(&request.body).unwrap();
        if body["session_id"].as_str().is_none_or(str::is_empty) {
            return json_reply(400, r#"{"detail":"no session"}"#);
        }
        let reply_id = body["id"].as_str().unwrap().to_owned();
        if let Some((chat, fields)) = &self.saved {
            chat.finish_reply(&reply_id, fields);
        }
        self.socket.send(reply_id).unwrap();
        json_reply(200, r#"{"status": true, "task_ids": ["task-1"]}"#)
    }
}
