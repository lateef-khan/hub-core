use std::sync::{Arc, Mutex};

use serde_json::Value;
use wiremock::{Request, Respond, ResponseTemplate};

use super::json_reply;

/// The saved chat record, as the chat calls answer it: a GET reads it and a POST replaces its
/// `chat`.
#[derive(Clone)]
pub struct FakeChat(Arc<Mutex<Value>>);

impl FakeChat {
    pub fn new(record: &str) -> Self {
        Self(Arc::new(Mutex::new(serde_json::from_str(record).unwrap())))
    }

    /// Sets `fields` on the reply message `reply_id` and marks it done.
    pub fn finish_reply(&self, reply_id: &str, fields: &Value) {
        let mut record = self.0.lock().unwrap();
        let reply = &mut record["chat"]["history"]["messages"][reply_id];
        for (name, value) in fields.as_object().unwrap() {
            reply[name] = value.clone();
        }
        reply["done"] = true.into();
        drop(record);
    }
}

impl Respond for FakeChat {
    fn respond(&self, request: &Request) -> ResponseTemplate {
        let mut record = self.0.lock().unwrap();
        if request.method == wiremock::http::Method::POST {
            let body: Value = serde_json::from_slice(&request.body).unwrap();
            record["chat"] = body["chat"].clone();
            return json_reply(200, "{}");
        }
        json_reply(200, record.to_string())
    }
}
