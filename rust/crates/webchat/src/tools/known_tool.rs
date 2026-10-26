use serde::Deserialize;

use super::human_request::HumanRequest;

/// A tool this program has, with its arguments. The tools that take none ignore what comes.
#[derive(Debug, Clone, PartialEq, Deserialize)]
#[serde(tag = "name", rename_all = "snake_case")]
pub enum KnownTool {
    BusinessHours,
    ListTeams,
    ListContactFields,
    RequestHuman {
        #[serde(default)]
        args: HumanRequest,
    },
}
