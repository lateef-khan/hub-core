use std::collections::HashMap;

use chrono::{DateTime, Utc};
use serde_json::Value;

use super::{OutsideParty, ReportStaff};
use crate::Error;
use crate::utils::json::{get, items, text};

/// What GoTo's report of one finished call says: the party outside, the company line, which
/// staff rang and answered, the queue, and whether a voicemail box took a message.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct CallReport {
    /// The `conversationSpaceId`.
    pub id: String,
    /// Whether staff placed the call. GoTo files a staff-to-staff call as outbound too.
    pub outbound: bool,
    pub created: DateTime<Utc>,
    pub ended: DateTime<Utc>,
    /// The party outside, or `None` for a staff-to-staff call or a hidden number.
    pub outside: Option<OutsideParty>,
    /// The company number the call came in on or went out from, in E.164.
    pub company_line: Option<String>,
    /// The staff in the call, one per extension, in the order they first appear.
    pub staff: Vec<ReportStaff>,
    /// The first call queue it went through.
    pub queue_name: Option<String>,
    /// Whether the caller hung up while a queue held them.
    pub queue_abandoned: bool,
    /// Whether a voicemail box took a message.
    pub voicemail: bool,
}

type FirstTimes = HashMap<(String, String), DateTime<Utc>>;

impl CallReport {
    /// Reads a `GET call-events-report/v1/reports/{id}` answer. Fails when the report has no
    /// `conversationSpaceId`, `callCreated` or `callEnded`, or a call state has no timestamp.
    pub fn read(report: &Value) -> Result<Self, Error> {
        let id = text(report, &["conversationSpaceId"]).ok_or_else(|| {
            Error::Malformed("A GoTo call report has no conversationSpaceId.".into())
        })?;
        let created = required_time(report, "callCreated", id)?;
        let ended = required_time(report, "callEnded", id)?;
        let outbound = text(report, &["direction"]) == Some("OUTBOUND");
        let firsts = first_times(report, id)?;
        let first_at = |participant: &str, status: &str| {
            firsts
                .get(&(participant.to_owned(), status.to_owned()))
                .copied()
        };

        let mut outside: Option<OutsideParty> = None;
        let mut company_line = None;
        let mut staff: Vec<ReportStaff> = Vec::new();

        for participant in items(report, "participants") {
            let participant_id = text(participant, &["id"]).unwrap_or_default();
            let Some(kind) = participant.get("type") else {
                continue;
            };
            match text(kind, &["value"]) {
                Some("PHONE_NUMBER") if outside.is_none() => {
                    // Inbound the caller is outside; outbound the callee is. A hidden caller's
                    // number is "Anonymous".
                    let side = if outbound { "callee" } else { "caller" };
                    match text(kind, &[side, "number"]).filter(|number| number.starts_with('+')) {
                        Some(number) => {
                            outside = Some(OutsideParty {
                                number: number.to_owned(),
                                caller_id_name: if outbound {
                                    None
                                } else {
                                    text(kind, &[side, "name"]).map(str::to_owned)
                                },
                                first_connected: first_at(participant_id, "CONNECTED"),
                            });
                            company_line = text(kind, &["number"]).map(str::to_owned);
                        }
                        None => {
                            if company_line.is_none() {
                                company_line = text(kind, &["number"]).map(str::to_owned);
                            }
                        }
                    }
                }
                Some("LINE" | "AGENT") => {
                    let Some(extension) = text(kind, &["extensionNumber"]) else {
                        continue;
                    };
                    let person = ReportStaff {
                        name: text(kind, &["name"]).unwrap_or(extension).to_owned(),
                        extension: extension.to_owned(),
                        first_ringing: first_at(participant_id, "RINGING"),
                        first_connected: first_at(participant_id, "CONNECTED"),
                    };
                    match staff.iter_mut().find(|seen| seen.extension == extension) {
                        Some(seen) => seen.merge(&person),
                        None => staff.push(person),
                    }
                }
                _ => {}
            }
        }

        let systems: Vec<&Value> = items(report, "interactiveVoiceResponseSystems")
            .filter_map(|system| get(system, &["type"]))
            .filter(|kind| kind.is_object())
            .collect();
        let queues: Vec<&&Value> = systems
            .iter()
            .filter(|kind| text(kind, &["value"]) == Some("CALL_QUEUE"))
            .collect();

        Ok(Self {
            id: id.to_owned(),
            outbound,
            created,
            ended,
            outside,
            company_line,
            staff,
            queue_name: queues
                .iter()
                .find_map(|queue| text(queue, &["queueName"]))
                .map(str::to_owned),
            queue_abandoned: queues
                .iter()
                .any(|queue| text(queue, &["leftQueueReason"]) == Some("ABANDON")),
            voicemail: systems.iter().any(|kind| {
                text(kind, &["value"]) == Some("VOICEMAIL")
                    && text(kind, &["voicemailStatus"]) == Some("SUCCESS")
            }),
        })
    }
}

fn required_time(element: &Value, field: &str, call_id: &str) -> Result<DateTime<Utc>, Error> {
    text(element, &[field])
        .and_then(|at| DateTime::parse_from_rfc3339(at).ok())
        .map(|at| at.with_timezone(&Utc))
        .ok_or_else(|| {
            Error::Malformed(format!("GoTo call report {call_id} has no valid {field}."))
        })
}

/// When each participant first showed each status, over every call state.
fn first_times(report: &Value, call_id: &str) -> Result<FirstTimes, Error> {
    let mut firsts = FirstTimes::new();
    for state in items(report, "callStates") {
        let at = required_time(state, "timestamp", call_id)?;
        for participant in items(state, "participants") {
            if let (Some(id), Some(status)) = (
                text(participant, &["id"]),
                text(participant, &["status", "value"]),
            ) {
                let first = firsts
                    .entry((id.to_owned(), status.to_owned()))
                    .or_insert(at);
                *first = (*first).min(at);
            }
        }
    }
    Ok(firsts)
}
