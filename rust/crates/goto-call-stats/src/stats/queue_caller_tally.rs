use goto::models::{QueueCallOutcome, QueueCaller, ServiceLevelMet};

use crate::tools::QueueCallerCounts;
use crate::utils::numbers::{nearest_mean, percent};

/// The queue visits of one row, counted as GoTo's Queue caller board counts them.
#[derive(Debug, Default)]
pub(crate) struct QueueCallerTally<'a> {
    visits: Vec<&'a QueueCaller>,
}

impl QueueCallerTally<'_> {
    pub(crate) fn counts(&self) -> QueueCallerCounts {
        let with = |outcome| {
            self.visits
                .iter()
                .copied()
                .filter(move |visit| visit.call_outcome == Some(outcome))
        };
        let count = |outcome| u32::try_from(with(outcome).count()).unwrap_or(u32::MAX);
        let calls = u32::try_from(self.visits.len()).unwrap_or(u32::MAX);
        let handled = count(QueueCallOutcome::Handled);
        let abandoned = count(QueueCallOutcome::Abandoned);
        let grouped = [
            QueueCallOutcome::Handled,
            QueueCallOutcome::Abandoned,
            QueueCallOutcome::OutflowedCustomer,
            QueueCallOutcome::OutflowedSystem,
            QueueCallOutcome::OutflowedUser,
            QueueCallOutcome::CallbackPending,
        ];

        let handled_waits = Seconds::of(with(QueueCallOutcome::Handled), |visit| visit.wait_time);
        let abandoned_waits =
            Seconds::of(with(QueueCallOutcome::Abandoned), |visit| visit.wait_time);
        let talk = Seconds::of(with(QueueCallOutcome::Handled), |visit| visit.talk_duration);
        let waited = self
            .visits
            .iter()
            .copied()
            .filter(|visit| visit.left_queue_reason.as_deref() != Some("JOINED_EMPTY"));
        let service_levels: Vec<ServiceLevelMet> = with(QueueCallOutcome::Handled)
            .filter_map(|visit| visit.met_service_level)
            .filter(|level| *level != ServiceLevelMet::NotApplicable)
            .collect();
        let met = service_levels
            .iter()
            .filter(|level| **level == ServiceLevelMet::Yes)
            .count();

        QueueCallerCounts {
            calls,
            handled,
            handled_percent: percent(handled, calls),
            abandoned,
            abandoned_percent: percent(abandoned, calls),
            outflowed_customer: count(QueueCallOutcome::OutflowedCustomer),
            outflowed_system: count(QueueCallOutcome::OutflowedSystem),
            outflowed_user: count(QueueCallOutcome::OutflowedUser),
            pending_callbacks: count(QueueCallOutcome::CallbackPending),
            other: u32::try_from(
                self.visits
                    .iter()
                    .filter(|visit| !visit.call_outcome.is_some_and(|it| grouped.contains(&it)))
                    .count(),
            )
            .unwrap_or(u32::MAX),
            abandon_sms_sent: u32::try_from(
                with(QueueCallOutcome::Abandoned)
                    .filter(|visit| visit.sms_sent == Some(true))
                    .count(),
            )
            .unwrap_or(u32::MAX),
            talk_seconds_total: talk.total,
            talk_seconds_avg: talk.mean(),
            speed_of_answer_seconds_avg: handled_waits.mean(),
            wait_for_answer_seconds_max: handled_waits.max(),
            time_to_abandon_seconds_avg: abandoned_waits.mean(),
            wait_before_abandon_seconds_max: abandoned_waits.max(),
            wait_seconds_avg: Seconds::of(waited, |visit| visit.wait_time).mean(),
            agent_ring_seconds_avg: Seconds::of(with(QueueCallOutcome::Handled), |visit| {
                visit.agent_ring_time
            })
            .mean(),
            call_seconds_avg: Seconds::of(with(QueueCallOutcome::Handled), |visit| visit.duration)
                .mean(),
            service_level_met_percent: percent(
                u32::try_from(met).unwrap_or(u32::MAX),
                u32::try_from(service_levels.len()).unwrap_or(u32::MAX),
            ),
        }
    }
}

impl<'a> FromIterator<&'a QueueCaller> for QueueCallerTally<'a> {
    fn from_iter<I: IntoIterator<Item = &'a QueueCaller>>(visits: I) -> Self {
        Self {
            visits: visits.into_iter().collect(),
        }
    }
}

/// Whole seconds GoTo gave, over the visits that have them.
struct Seconds {
    total: u64,
    count: u32,
    max: Option<u64>,
}

impl Seconds {
    fn of<'a>(
        visits: impl Iterator<Item = &'a QueueCaller>,
        field: impl Fn(&QueueCaller) -> Option<u64>,
    ) -> Self {
        let values: Vec<u64> = visits.filter_map(field).collect();
        Self {
            total: values.iter().sum(),
            count: u32::try_from(values.len()).unwrap_or(u32::MAX),
            max: values.iter().copied().max(),
        }
    }

    fn mean(&self) -> Option<u32> {
        nearest_mean(self.total, self.count)
    }

    fn max(&self) -> Option<u32> {
        self.max.map(|max| u32::try_from(max).unwrap_or(u32::MAX))
    }
}
