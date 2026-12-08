use schemars::JsonSchema;
use serde::Serialize;

/// The counts of one row, or of the whole range. Inbound calls add up:
/// `inbound = answered + missed + voicemail + abandoned_in_queue + other_unanswered`.
#[derive(Debug, Clone, Default, PartialEq, Serialize, JsonSchema)]
pub struct CallCounts {
    pub calls: u32,
    pub inbound: u32,
    pub outbound: u32,
    /// Inbound calls a staff line took part in.
    pub answered: u32,
    /// Inbound calls no staff line took and GoTo marks as missed.
    pub missed: u32,
    /// Inbound calls no staff line took that reached voicemail.
    pub voicemail: u32,
    /// Inbound calls no staff line took where the caller hung up while a queue held them.
    pub abandoned_in_queue: u32,
    /// Inbound calls no staff line took, for any other reason.
    pub other_unanswered: u32,
    /// `answered / inbound`, from 0 to 1; empty with no inbound call.
    pub answer_rate: Option<f64>,
    /// Over answered inbound and connected outbound calls; see `notes` for what it holds.
    pub talk_seconds_total: u64,
    pub talk_seconds_avg: Option<f64>,
    pub talk_seconds_max: u32,
}
