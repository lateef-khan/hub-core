use crate::stats::SummaryCall;
use crate::tools::{CallCounts, Direction, Outcome};
use crate::utils::numbers::{mean, rate};

/// The counts of a set of calls, made by collecting the calls.
#[derive(Debug, Clone, Default)]
pub(crate) struct CallTally {
    counts: CallCounts,
    talked: u32,
}

impl CallTally {
    fn add(mut self, call: &SummaryCall) -> Self {
        let counts = &mut self.counts;
        counts.calls += 1;
        match call.direction {
            Direction::Inbound => counts.inbound += 1,
            Direction::Outbound => counts.outbound += 1,
        }
        match call.outcome {
            Outcome::Answered => counts.answered += 1,
            Outcome::Missed => counts.missed += 1,
            Outcome::Voicemail => counts.voicemail += 1,
            Outcome::AbandonedInQueue => counts.abandoned_in_queue += 1,
            Outcome::OtherUnanswered => counts.other_unanswered += 1,
            Outcome::Connected | Outcome::NotConnected => {}
        }
        if let Some(seconds) = call.talk_seconds {
            self.talked += 1;
            counts.talk_seconds_total += u64::from(seconds);
            counts.talk_seconds_max = counts.talk_seconds_max.max(seconds);
        }
        self
    }

    pub(crate) fn counts(&self) -> CallCounts {
        CallCounts {
            answer_rate: rate(self.counts.answered, self.counts.inbound),
            talk_seconds_avg: mean(self.counts.talk_seconds_total, self.talked),
            ..self.counts.clone()
        }
    }
}

impl<'a> FromIterator<&'a SummaryCall> for CallTally {
    fn from_iter<I: IntoIterator<Item = &'a SummaryCall>>(calls: I) -> Self {
        calls.into_iter().fold(Self::default(), Self::add)
    }
}
