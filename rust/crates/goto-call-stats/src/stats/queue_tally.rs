use crate::queue_cache::QueueVisit;
use crate::tools::QueueCounts;
use crate::utils::numbers::{mean, rate, rounded};

/// The counts of one queue row, made by collecting its queue visits.
#[derive(Debug, Clone, Default)]
pub(crate) struct QueueTally {
    counts: QueueCounts,
    wait_ms_total: u64,
    waited: u32,
    longest_ms: Option<u64>,
}

impl QueueTally {
    fn add(mut self, visit: &QueueVisit) -> Self {
        let counts = &mut self.counts;
        counts.offered += 1;
        match visit.left.as_deref() {
            Some("ANSWERED") => counts.answered += 1,
            Some("ABANDON") => counts.abandoned += 1,
            _ => counts.other_left += 1,
        }
        if let Some(wait) = visit.wait_ms {
            self.waited += 1;
            self.wait_ms_total += wait;
            self.longest_ms = Some(self.longest_ms.unwrap_or_default().max(wait));
        }
        self
    }

    pub(crate) fn counts(&self) -> QueueCounts {
        let seconds = |millis: f64| rounded(millis / 1000.0, 1);
        QueueCounts {
            answer_rate: rate(self.counts.answered, self.counts.offered),
            wait_seconds_avg: mean(self.wait_ms_total, self.waited).map(seconds),
            wait_seconds_max: self
                .longest_ms
                .and_then(|millis| u32::try_from(millis).ok())
                .map(|millis| seconds(f64::from(millis))),
            ..self.counts.clone()
        }
    }
}

impl<'a> FromIterator<&'a QueueVisit> for QueueTally {
    fn from_iter<I: IntoIterator<Item = &'a QueueVisit>>(visits: I) -> Self {
        visits.into_iter().fold(Self::default(), Self::add)
    }
}
