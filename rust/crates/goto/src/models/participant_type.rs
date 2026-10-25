use serde::Deserialize;

use super::{LineParticipant, PhoneNumberParticipant};

/// What a participant is, by the `value` GoTo gives it.
#[derive(Debug, Clone, PartialEq, Eq, Default, Deserialize)]
#[serde(tag = "value", rename_all = "SCREAMING_SNAKE_CASE")]
pub enum ParticipantType {
    Line(LineParticipant),
    /// A call queue's agent, which call reports list besides the line.
    Agent(LineParticipant),
    PhoneNumber(PhoneNumberParticipant),
    /// A kind this SDK does not read, or a participant with no type.
    #[default]
    #[serde(other)]
    Other,
}
