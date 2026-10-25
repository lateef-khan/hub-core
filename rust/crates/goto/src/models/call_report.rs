use std::collections::HashMap;

use chrono::{DateTime, Utc};
use serde::Deserialize;
use serde_with::{DefaultOnNull, VecSkipError, serde_as};

use super::{
    CallDirection, CallParticipant, CallState, IvrSystem, IvrSystemType, OutsideParty,
    ParticipantType, ReportStaff,
};
use crate::Error;
use crate::utils::json;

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

/// A `GET call-events-report/v1/reports/{id}` answer, as GoTo sends it.
#[serde_as]
#[derive(Debug, Deserialize)]
#[serde(rename_all = "camelCase")]
struct CallReportAnswer {
    conversation_space_id: Option<String>,
    call_created: Option<DateTime<Utc>>,
    call_ended: Option<DateTime<Utc>>,
    direction: Option<CallDirection>,
    #[serde_as(as = "DefaultOnNull<VecSkipError<_>>")]
    #[serde(default)]
    participants: Vec<CallParticipant>,
    #[serde_as(as = "DefaultOnNull<VecSkipError<_>>")]
    #[serde(default)]
    interactive_voice_response_systems: Vec<IvrSystem>,
    #[serde_as(as = "DefaultOnNull<VecSkipError<_>>")]
    #[serde(default)]
    call_states: Vec<CallState>,
}

type FirstTimes = HashMap<(String, String), DateTime<Utc>>;

impl CallReport {
    /// Reads a `GET call-events-report/v1/reports/{id}` answer. Fails with
    /// [`Error::Malformed`] when the report has no `conversationSpaceId`, `callCreated` or
    /// `callEnded`, or a call state has no timestamp.
    pub fn from_json(answer: &str) -> Result<Self, Error> {
        Self::from_answer(json::parse(answer)?)
    }

    fn from_answer(report: CallReportAnswer) -> Result<Self, Error> {
        let id = report.conversation_space_id.ok_or_else(|| {
            Error::Malformed("A GoTo call report has no conversationSpaceId.".into())
        })?;
        let created = required_time(report.call_created, "callCreated", &id)?;
        let ended = required_time(report.call_ended, "callEnded", &id)?;
        let outbound = report.direction == Some(CallDirection::Outbound);
        let firsts = first_times(&report.call_states, &id)?;
        let first_at = |participant: &str, status: &str| {
            firsts
                .get(&(participant.to_owned(), status.to_owned()))
                .copied()
        };

        let mut outside: Option<OutsideParty> = None;
        let mut company_line = None;
        let mut staff: Vec<ReportStaff> = Vec::new();

        for participant in &report.participants {
            let participant_id = participant.id.as_deref().unwrap_or_default();
            match &participant.kind {
                ParticipantType::PhoneNumber(phone) if outside.is_none() => {
                    // Inbound the caller is outside; outbound the callee is. A hidden caller's
                    // number is "Anonymous".
                    let side = if outbound {
                        &phone.callee
                    } else {
                        &phone.caller
                    };
                    let number = side
                        .as_ref()
                        .and_then(|party| party.number.as_deref())
                        .filter(|number| number.starts_with('+'));
                    match number {
                        Some(number) => {
                            outside = Some(OutsideParty {
                                number: number.to_owned(),
                                caller_id_name: if outbound {
                                    None
                                } else {
                                    side.as_ref().and_then(|party| party.name.clone())
                                },
                                first_connected: first_at(participant_id, "CONNECTED"),
                            });
                            company_line.clone_from(&phone.number);
                        }
                        None => {
                            if company_line.is_none() {
                                company_line.clone_from(&phone.number);
                            }
                        }
                    }
                }
                ParticipantType::Line(line) | ParticipantType::Agent(line) => {
                    let Some(extension) = line.extension_number.as_deref() else {
                        continue;
                    };
                    let person = ReportStaff {
                        name: line.name.as_deref().unwrap_or(extension).to_owned(),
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

        let systems = &report.interactive_voice_response_systems;
        let queues: Vec<_> = systems
            .iter()
            .filter_map(|system| match &system.kind {
                IvrSystemType::CallQueue(queue) => Some(queue),
                _ => None,
            })
            .collect();

        Ok(Self {
            id,
            outbound,
            created,
            ended,
            outside,
            company_line,
            staff,
            queue_name: queues.iter().find_map(|queue| queue.queue_name.clone()),
            queue_abandoned: queues
                .iter()
                .any(|queue| queue.left_queue_reason.as_deref() == Some("ABANDON")),
            voicemail: systems.iter().any(|system| {
                matches!(&system.kind, IvrSystemType::Voicemail(box_)
                    if box_.voicemail_status.as_deref() == Some("SUCCESS"))
            }),
        })
    }
}

fn required_time(
    at: Option<DateTime<Utc>>,
    field: &str,
    call_id: &str,
) -> Result<DateTime<Utc>, Error> {
    at.ok_or_else(|| Error::Malformed(format!("GoTo call report {call_id} has no valid {field}.")))
}

/// When each participant first showed each status, over every call state.
fn first_times(states: &[CallState], call_id: &str) -> Result<FirstTimes, Error> {
    let mut firsts = FirstTimes::new();
    for state in states {
        let at = required_time(state.timestamp, "timestamp", call_id)?;
        for participant in &state.participants {
            if let (Some(id), Some(status)) = (&participant.id, &participant.status) {
                let first = firsts
                    .entry((id.clone(), status.value.clone()))
                    .or_insert(at);
                *first = (*first).min(at);
            }
        }
    }
    Ok(firsts)
}
