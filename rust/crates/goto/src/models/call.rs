use serde_json::Value;

use super::CallLine;
use crate::utils::json::{get, items, text};

/// What one call event says about a call: which call, which way, the number outside the company,
/// and the staff lines in it.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Call {
    /// The `conversationSpaceId`, the same on every event of one call.
    pub id: String,
    /// `STARTING`, `ACTIVE` or `ENDING`.
    pub state: String,
    /// Whether staff placed the call.
    pub outbound: bool,
    /// The caller of an inbound call or the callee of an outbound one, in E.164.
    pub outside_number: Option<String>,
    /// The staff lines in the call now. A ring group rings several at once.
    pub lines: Vec<CallLine>,
}

impl Call {
    /// Reads a `call-state` event. A `PHONE_NUMBER` participant's own `number` is the company's
    /// line; the outside party is under `caller` or `callee`. `None` when the event is not about
    /// a call.
    pub fn read(event: &Value) -> Option<Self> {
        let metadata = get(event, &["content", "metadata"])?;
        let state = get(event, &["content", "state"])?;
        let id = text(metadata, &["conversationSpaceId"])?;

        let outbound = text(metadata, &["direction"]) == Some("OUTBOUND");
        let side = if outbound { "callee" } else { "caller" };
        let mut outside = None;
        let mut lines = Vec::new();

        for participant in items(state, "participants") {
            let Some(kind) = participant.get("type") else {
                continue;
            };
            match text(kind, &["value"]) {
                Some("LINE") => {
                    if let Some(line_id) = text(kind, &["lineId"]) {
                        lines.push(CallLine {
                            line_id: line_id.to_owned(),
                            extension: text(kind, &["extensionNumber"])
                                .unwrap_or_default()
                                .to_owned(),
                            status: text(participant, &["status", "value"])
                                .unwrap_or_default()
                                .to_owned(),
                        });
                    }
                }
                Some("PHONE_NUMBER") if outside.is_none() => {
                    outside = text(kind, &[side, "number"]).map(str::to_owned);
                }
                _ => {}
            }
        }

        Some(Self {
            id: id.to_owned(),
            state: text(state, &["type"]).unwrap_or_default().to_owned(),
            outbound,
            outside_number: outside,
            lines,
        })
    }
}
