use schemars::JsonSchema;
use serde::Deserialize;

use super::Direction;

/// Which calls to count by direction.
#[derive(Debug, Clone, Copy, Default, PartialEq, Eq, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
pub enum DirectionFilter {
    Inbound,
    Outbound,
    #[default]
    All,
}

impl DirectionFilter {
    pub fn lets_in(self, direction: Direction) -> bool {
        match self {
            Self::Inbound => direction == Direction::Inbound,
            Self::Outbound => direction == Direction::Outbound,
            Self::All => true,
        }
    }
}
