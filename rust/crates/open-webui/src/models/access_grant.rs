use serde::{Deserialize, Serialize};

/// Who may use a model, tool or connection: here always a group with read access.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct AccessGrant {
    pub principal_type: String,
    pub principal_id: String,
    pub permission: String,
}

impl AccessGrant {
    pub fn group_read(group_id: impl Into<String>) -> Self {
        Self {
            principal_type: "group".into(),
            principal_id: group_id.into(),
            permission: "read".into(),
        }
    }
}
