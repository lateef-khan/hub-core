use serde_json::Value;
use tokio::sync::mpsc::UnboundedSender;
use wiremock::{Request, Respond, ResponseTemplate};

use super::json_reply;

pub struct Trigger(pub(super) UnboundedSender<String>);

impl Respond for Trigger {
    fn respond(&self, request: &Request) -> ResponseTemplate {
        let body: Value = serde_json::from_slice(&request.body).unwrap();
        self.0
            .send(body["id"].as_str().unwrap().to_owned())
            .unwrap();
        json_reply(200, r#"{"status": true, "task_id": "task-1"}"#)
    }
}
