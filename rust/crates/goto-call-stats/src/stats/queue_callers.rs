use chrono::{DateTime, Utc};
use chrono_tz::Tz;
use goto::models::{QueueCallOutcome, QueueCaller, ServiceLevelMet};
use itertools::Itertools;

use super::{LONGEST_REPORT_DAYS, QueueCallerTally, Stats, StatsError, paging, wanted};
use crate::tools::{
    QueueCallerGroupBy, QueueCallerRow, QueueCallersAnswer, QueueCallersAsk, QueuedCaller,
};
use crate::utils::local_days::day_range;
use crate::utils::masked_number::masked_number;

impl Stats {
    pub async fn queue_callers(
        &self,
        ask: QueueCallersAsk,
    ) -> Result<QueueCallersAnswer, StatsError> {
        let (start, end) = day_range(&ask.from, &ask.to, self.zone).map_err(StatsError::Ask)?;
        self.check_range(start, end, LONGEST_REPORT_DAYS)?;
        let (offset, limit) = paging(ask.limit, ask.cursor.as_deref())?;
        let visits = self.read_queue_callers(start, end).await?;

        let queue = wanted(ask.queue.as_deref());
        let agent = wanted(ask.agent.as_deref());
        let mut kept: Vec<&QueueCaller> = visits
            .iter()
            .filter(|visit| {
                queue.is_none_or(|queue| {
                    visit.queue.as_ref().is_some_and(|it| {
                        it.name
                            .as_deref()
                            .is_some_and(|name| name.trim().eq_ignore_ascii_case(queue))
                            || it.id.as_deref() == Some(queue)
                    })
                })
            })
            .filter(|visit| {
                agent.is_none_or(|agent| {
                    agent_name(visit).is_some_and(|name| name.eq_ignore_ascii_case(agent))
                })
            })
            .collect();

        let rows = kept
            .iter()
            .map(|visit| (group(visit, ask.group_by, self.zone), *visit))
            .into_group_map()
            .into_iter()
            .sorted_by(|(a, _), (b, _)| a.cmp(b))
            .map(|(group, visits)| QueueCallerRow {
                group,
                counts: visits.into_iter().collect::<QueueCallerTally>().counts(),
            })
            .collect();
        let totals = kept.iter().copied().collect::<QueueCallerTally>().counts();

        let matching = kept.len();
        let mut notes = vec![
            "These are the numbers of GoTo's Queue caller board, from its Contact Center Analytics. GoTo gives each caller's times in whole seconds, so talk_seconds_total can be a few seconds under the board's.".to_owned(),
        ];
        if end > (self.clock)() {
            notes.push(
                "The range runs past now: a caller still in a queue is not counted yet.".into(),
            );
        }
        let callers = if ask.list_callers {
            notes.push(
                "A caller shows only the last 4 digits of their number, and never a name.".into(),
            );
            kept.sort_by_key(|visit| std::cmp::Reverse(visit.start_time));
            kept.iter()
                .skip(offset)
                .take(limit)
                .map(|visit| self.queued(visit))
                .collect()
        } else {
            Vec::new()
        };
        let next = offset + callers.len();
        Ok(QueueCallersAnswer {
            time_zone: self.zone.name().into(),
            rows,
            totals,
            matching_callers: u32::try_from(matching).unwrap_or(u32::MAX),
            next_cursor: (ask.list_callers && next < matching).then(|| next.to_string()),
            callers,
            notes,
        })
    }

    fn queued(&self, visit: &QueueCaller) -> QueuedCaller {
        QueuedCaller {
            call_id: visit.conversation_space_ids.first().cloned(),
            started: visit
                .start_time
                .map(|at| at.with_timezone(&self.zone).to_rfc3339())
                .unwrap_or_default(),
            queue: queue_name(visit),
            outcome: visit.call_outcome.map_or("unknown", outcome_name).into(),
            left_queue_reason: visit.left_queue_reason.clone(),
            agent: agent_name(visit).map(str::to_owned),
            wait_seconds: visit.wait_time,
            agent_ring_seconds: visit.agent_ring_time,
            talk_seconds: visit.talk_duration,
            call_seconds: visit.duration,
            service_level_met: match visit.met_service_level {
                Some(ServiceLevelMet::Yes) => Some(true),
                Some(ServiceLevelMet::No) => Some(false),
                _ => None,
            },
            company_line: visit.dialed_number_name.clone(),
            callback_requested: visit.callback_requested,
            caller_number_masked: masked_number(
                visit
                    .caller
                    .as_ref()
                    .and_then(|caller| caller.number.as_deref()),
            ),
        }
    }
}

fn group(visit: &QueueCaller, by: QueueCallerGroupBy, zone: Tz) -> String {
    let local = |format: &str| {
        visit
            .start_time
            .map(|at: DateTime<Utc>| at.with_timezone(&zone).format(format).to_string())
            .unwrap_or_default()
    };
    match by {
        QueueCallerGroupBy::Queue => queue_name(visit),
        QueueCallerGroupBy::Day => local("%Y-%m-%d"),
        QueueCallerGroupBy::Hour => local("%Y-%m-%d %H:00"),
    }
}

/// GoTo keeps a space a queue's name ends with; the board does not show it.
fn queue_name(visit: &QueueCaller) -> String {
    visit
        .queue
        .as_ref()
        .and_then(|queue| queue.name.as_deref().or(queue.id.as_deref()))
        .map_or_else(|| "unnamed queue".to_owned(), |name| name.trim().to_owned())
}

/// The agent's name without the line GoTo names after it, `Avery Stone (on Avery Stone)`.
fn agent_name(visit: &QueueCaller) -> Option<&str> {
    let name = visit.agent.as_ref()?.name.as_deref()?;
    Some(
        name.split_once(" (on ")
            .map_or(name, |(agent, _)| agent)
            .trim(),
    )
    .filter(|name| !name.is_empty())
}

fn outcome_name(outcome: QueueCallOutcome) -> &'static str {
    match outcome {
        QueueCallOutcome::Handled => "handled",
        QueueCallOutcome::Abandoned => "abandoned",
        QueueCallOutcome::CallbackPending => "callback_pending",
        QueueCallOutcome::Outflowed => "outflowed",
        QueueCallOutcome::OutflowedCustomer => "outflowed_customer",
        QueueCallOutcome::OutflowedSystem => "outflowed_system",
        QueueCallOutcome::OutflowedUser => "outflowed_user",
        QueueCallOutcome::Timedout => "timed_out",
        QueueCallOutcome::Transfered => "transferred",
        QueueCallOutcome::Other => "unknown",
    }
}
