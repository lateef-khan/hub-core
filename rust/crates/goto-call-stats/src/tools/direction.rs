use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

/// Which way a call went. GoTo files a staff-to-staff call as outbound.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
pub enum Direction {
    Inbound,
    Outbound,
}
