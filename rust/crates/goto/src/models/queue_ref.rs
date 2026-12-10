use serde::Deserialize;

/// A call queue, by id and name.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct QueueRef {
    pub id: Option<String>,
    pub name: Option<String>,
}
