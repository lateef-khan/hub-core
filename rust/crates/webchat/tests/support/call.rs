use serde_json::Value;

#[derive(Debug, Clone)]
pub struct Call {
    pub method: String,
    pub route: String,
    pub query: String,
    pub token: String,
    pub body: Value,
}
