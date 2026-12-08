use chrono::{DateTime, Utc};
use goto::models::{
    CallDirection, CallerOutcome, ParticipantType, ReportSummaryItem, SummaryParty,
};

use crate::tools::{Direction, Outcome, StaffLine};

/// One call of GoTo's call list, with this feature's meanings. The rules are written out in
/// `docs/rust/goto-call-stats.md`.
#[derive(Debug, Clone, PartialEq, Eq)]
pub(crate) struct SummaryCall {
    pub(crate) id: String,
    pub(crate) created: DateTime<Utc>,
    pub(crate) direction: Direction,
    pub(crate) outcome: Outcome,
    /// The company number the call came in on or went out from.
    pub(crate) company_number: Option<String>,
    /// Inbound, the staff lines that took part; outbound, the line that placed it.
    pub(crate) staff: Vec<StaffLine>,
    pub(crate) talk_seconds: Option<u32>,
    /// The party outside, as GoTo gives it. Only ever shown masked.
    pub(crate) outside_number: Option<String>,
}

impl SummaryCall {
    /// `None` when GoTo left out the call's id, its start or its direction.
    pub(crate) fn from_item(item: &ReportSummaryItem) -> Option<Self> {
        let id = item.conversation_space_id.clone()?;
        let created = item.call_created?;

        let (direction, outcome, company_number, staff, outside_number) = match item.direction? {
            CallDirection::Inbound => {
                let staff = staff_lines(item.participants.iter());
                // The dial plan answers every inbound call at once, so `callAnswered` does not
                // say a person did; a staff line among the participants does.
                let outcome = if staff.is_empty() {
                    match item.caller_outcome {
                        Some(CallerOutcome::Missed) => Outcome::Missed,
                        Some(CallerOutcome::Voicemail) => Outcome::Voicemail,
                        Some(CallerOutcome::LeftQueue) => Outcome::AbandonedInQueue,
                        _ => Outcome::OtherUnanswered,
                    }
                } else {
                    Outcome::Answered
                };
                let caller = item.caller.as_ref();
                let company_number = caller.and_then(company_number);
                // A caller that is not a company number's caller is a staff line: no one outside.
                let outside = company_number.as_ref().and_then(|_| caller?.number.clone());
                (Direction::Inbound, outcome, company_number, staff, outside)
            }
            CallDirection::Outbound => {
                let outcome = if item.call_answered.is_some() {
                    Outcome::Connected
                } else {
                    Outcome::NotConnected
                };
                let dialed = item
                    .participants
                    .iter()
                    .find(|party| matches!(party.kind, ParticipantType::PhoneNumber(_)));
                (
                    Direction::Outbound,
                    outcome,
                    dialed.and_then(company_number),
                    staff_lines(item.caller.iter()),
                    dialed.and_then(|party| party.number.clone()),
                )
            }
            CallDirection::Other => return None,
        };

        let talked = matches!(outcome, Outcome::Answered | Outcome::Connected);
        let talk_seconds = match (talked, item.call_answered, item.call_ended) {
            (true, Some(answered), Some(ended)) => {
                let millis = (ended - answered).num_milliseconds().max(0);
                u32::try_from((millis + 500) / 1000).ok()
            }
            _ => None,
        };

        Some(Self {
            id,
            created,
            direction,
            outcome,
            company_number,
            staff,
            talk_seconds,
            outside_number,
        })
    }
}

/// Each staff line once, by extension, in the order GoTo lists them.
fn staff_lines<'a>(parties: impl Iterator<Item = &'a SummaryParty>) -> Vec<StaffLine> {
    let mut lines: Vec<StaffLine> = Vec::new();
    for party in parties {
        let ParticipantType::Line(_) = party.kind else {
            continue;
        };
        let Some(extension) = party.number.clone().filter(|number| !number.is_empty()) else {
            continue;
        };
        if lines.iter().any(|line| line.extension == extension) {
            continue;
        }
        let name = party
            .name
            .clone()
            .filter(|name| !name.is_empty())
            .unwrap_or_else(|| extension.clone());
        lines.push(StaffLine { name, extension });
    }
    lines
}

fn company_number(party: &SummaryParty) -> Option<String> {
    match &party.kind {
        ParticipantType::PhoneNumber(line) => line.number.clone(),
        _ => None,
    }
}
