use std::collections::HashMap;

use chrono::{DateTime, Utc};
use serde::Deserialize;
use serde_with::{DefaultOnNull, VecSkipError, serde_as};

use super::{
    CallDirection, CallParticipant, CallState, IvrCallQueue, IvrSystem, IvrSystemType, LineLeg,
    LineParticipant, OutsideParty, ParticipantType, PhoneNumberParticipant, ReportStaff,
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
    /// Every call queue it went through, in the order GoTo lists them.
    pub queues: Vec<IvrCallQueue>,
    /// Whether the caller hung up while a queue held them.
    pub queue_abandoned: bool,
    /// Whether a voicemail box took a message.
    pub voicemail: bool,
    /// Each time a staff line was in the call, in the order they first appear.
    pub lines: Vec<LineLeg>,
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
        let lines = line_legs(&report.call_states, ended);

        let mut outside: Option<OutsideParty> = None;
        let mut company_line = None;
        let mut staff: Vec<ReportStaff> = Vec::new();

        for participant in &report.participants {
            let participant_id = participant.id.as_deref().unwrap_or_default();
            match &participant.kind {
                ParticipantType::PhoneNumber(phone) if outside.is_none() => {
                    let connected = first_at(&firsts, participant_id, "CONNECTED");
                    outside = outside_party(phone, outbound, connected);

                    if outside.is_some() || company_line.is_none() {
                        company_line.clone_from(&phone.number);
                    }
                }
                ParticipantType::Line(line) | ParticipantType::Agent(line) => {
                    add_staff(&mut staff, line, &firsts, participant_id);
                }
                _ => {}
            }
        }

        let systems = &report.interactive_voice_response_systems;
        let queues: Vec<IvrCallQueue> = systems
            .iter()
            .filter_map(|system| match &system.kind {
                IvrSystemType::CallQueue(queue) => Some(queue.clone()),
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
            queues,
            lines,
        })
    }
}

/// Inbound the caller is outside; outbound the callee is. A hidden caller's number is
/// "Anonymous", so it is not one.
fn outside_party(
    phone: &PhoneNumberParticipant,
    outbound: bool,
    first_connected: Option<DateTime<Utc>>,
) -> Option<OutsideParty> {
    let side = if outbound {
        &phone.callee
    } else {
        &phone.caller
    };
    let side = side.as_ref()?;
    let number = side
        .number
        .as_deref()
        .filter(|number| number.starts_with('+'))?;

    Some(OutsideParty {
        number: number.to_owned(),
        caller_id_name: if outbound { None } else { side.name.clone() },
        first_connected,
    })
}

/// One person per extension: a phone seen again keeps the earliest of each time.
fn add_staff(
    staff: &mut Vec<ReportStaff>,
    line: &LineParticipant,
    firsts: &FirstTimes,
    participant_id: &str,
) {
    let Some(extension) = line.extension_number.as_deref() else {
        return;
    };
    let person = ReportStaff {
        name: line.name.as_deref().unwrap_or(extension).to_owned(),
        extension: extension.to_owned(),
        first_ringing: first_at(firsts, participant_id, "RINGING"),
        first_connected: first_at(firsts, participant_id, "CONNECTED"),
    };

    match staff.iter_mut().find(|seen| seen.extension == extension) {
        Some(seen) => seen.merge(&person),
        None => staff.push(person),
    }
}

fn first_at(firsts: &FirstTimes, participant: &str, status: &str) -> Option<DateTime<Utc>> {
    firsts
        .get(&(participant.to_owned(), status.to_owned()))
        .copied()
}

fn required_time(
    at: Option<DateTime<Utc>>,
    field: &str,
    call_id: &str,
) -> Result<DateTime<Utc>, Error> {
    at.ok_or_else(|| Error::Malformed(format!("GoTo call report {call_id} has no valid {field}.")))
}

/// The line legs of the call states, by participant id: GoTo gives each ring its own.
fn line_legs(states: &[CallState], call_ended: DateTime<Utc>) -> Vec<LineLeg> {
    let mut states: Vec<&CallState> = states.iter().collect();
    states.sort_by_key(|state| state.sequence_number);

    let mut legs: Vec<(String, LineLeg, usize)> = Vec::new();
    for (index, state) in states.iter().enumerate() {
        let Some(at) = state.timestamp else { continue };
        for participant in &state.participants {
            let (Some(id), ParticipantType::Line(line)) = (&participant.id, &participant.kind)
            else {
                continue;
            };
            let position = match legs.iter().position(|(seen, ..)| seen == id) {
                Some(position) => position,
                None => {
                    let extension = line.extension_number.clone().unwrap_or_default();
                    let name = line.name.clone().unwrap_or_else(|| extension.clone());
                    let leg = LineLeg {
                        name,
                        extension,
                        ringing: None,
                        connected: None,
                        ended: call_ended,
                    };
                    legs.push((id.clone(), leg, index));
                    legs.len() - 1
                }
            };
            let (_, leg, last) = &mut legs[position];
            *last = index;
            match participant
                .status
                .as_ref()
                .map(|status| status.value.as_str())
            {
                Some("RINGING") => leg.ringing = leg.ringing.or(Some(at)),
                Some("CONNECTED") => leg.connected = leg.connected.or(Some(at)),
                Some("DISCONNECTING") if leg.ended == call_ended => leg.ended = at,
                _ => {}
            }
        }
    }

    legs.into_iter()
        .map(|(_, mut leg, last)| {
            if leg.ended == call_ended
                && let Some(after) = states.get(last + 1).and_then(|state| state.timestamp)
            {
                leg.ended = after;
            }
            leg
        })
        .collect()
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
