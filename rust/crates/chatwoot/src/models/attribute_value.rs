use std::collections::BTreeMap;

use serde::{Deserialize, Serialize};

/// One custom attribute value. The account chooses the keys, and Chatwoot's attribute kinds
/// (text, number, link, date, list, checkbox) all come as one of these. Chatwoot keeps the
/// attributes as free JSON, and anyone with the API can store a list or an object there, so
/// those read too: one odd value must not fail the whole contact or conversation.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(untagged)]
pub enum AttributeValue {
    Bool(bool),
    Integer(i64),
    /// A whole number above `i64::MAX`, kept exact.
    Unsigned(u64),
    Float(f64),
    Text(String),
    List(Vec<AttributeValue>),
    Object(BTreeMap<String, AttributeValue>),
    Null,
}

impl AttributeValue {
    pub fn as_bool(&self) -> Option<bool> {
        match self {
            Self::Bool(value) => Some(*value),
            _ => None,
        }
    }

    pub fn as_str(&self) -> Option<&str> {
        match self {
            Self::Text(value) => Some(value),
            _ => None,
        }
    }
}

impl From<&str> for AttributeValue {
    fn from(value: &str) -> Self {
        Self::Text(value.to_owned())
    }
}

impl From<String> for AttributeValue {
    fn from(value: String) -> Self {
        Self::Text(value)
    }
}

impl From<bool> for AttributeValue {
    fn from(value: bool) -> Self {
        Self::Bool(value)
    }
}

impl From<i64> for AttributeValue {
    fn from(value: i64) -> Self {
        Self::Integer(value)
    }
}
