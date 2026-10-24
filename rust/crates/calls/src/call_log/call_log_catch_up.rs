use std::sync::Arc;
use std::sync::atomic::{AtomicBool, Ordering};

use chrono::{DateTime, SecondsFormat, TimeDelta, Utc};
use goto::GoToClient;
use tokio::time::{MissedTickBehavior, interval};

use super::{CallLogOptions, CallLogQueue};
use crate::clock::Clock;

/// A stop for a page marker that never runs out.
const MAX_PAGES: usize = 50;

const LONG_BACKFILL: TimeDelta = TimeDelta::days(7);

/// At start and then every `catch_up_every`, queues every call that ended in the last
/// `catch_up_window`. The first pass begins at `catch_up_from` when it is set. The passes
/// overlap; the copier leaves a call it already copied alone.
pub struct CallLogCatchUp {
    goto: GoToClient,
    queue: Arc<CallLogQueue>,
    options: CallLogOptions,
    clock: Clock,
    ran_once: AtomicBool,
}

impl std::fmt::Debug for CallLogCatchUp {
    fn fmt(&self, formatter: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        formatter
            .debug_struct("CallLogCatchUp")
            .field("options", &self.options)
            .finish_non_exhaustive()
    }
}

impl CallLogCatchUp {
    pub fn new(
        goto: GoToClient,
        queue: Arc<CallLogQueue>,
        options: CallLogOptions,
        clock: Clock,
    ) -> Self {
        Self {
            goto,
            queue,
            options,
            clock,
            ran_once: AtomicBool::new(false),
        }
    }

    /// Runs a pass at once and then one every `catch_up_every`, for as long as the program runs.
    pub async fn run(&self) {
        let mut ticker = interval(self.options.catch_up_every);
        ticker.set_missed_tick_behavior(MissedTickBehavior::Delay);
        loop {
            ticker.tick().await;
            self.run_once().await;
        }
    }

    /// One pass: walks GoTo's call list one day at a time, oldest first, and queues each call
    /// worth a note. Only the first pass reads `catch_up_from`. A day GoTo fails on is logged
    /// and the walk goes on to the next. Gives how many calls it queued.
    pub async fn run_once(&self) -> usize {
        let now = (self.clock)();
        let first = !self.ran_once.swap(true, Ordering::SeqCst);
        let window = TimeDelta::from_std(self.options.catch_up_window).unwrap_or(TimeDelta::zero());
        let from = first
            .then_some(self.options.catch_up_from)
            .flatten()
            .unwrap_or(now - window);

        self.warn_of_a_long_backfill(from, now);

        let mut queued = 0;
        let mut start = from;
        while start < now {
            let end = (start + TimeDelta::days(1)).min(now);
            queued += self.queue_window(start, end).await;
            start += TimeDelta::days(1);
        }
        tracing::info!(
            "The call log catch-up queued {queued} calls since {}.",
            shown(from)
        );
        queued
    }

    fn warn_of_a_long_backfill(&self, from: DateTime<Utc>, now: DateTime<Utc>) {
        if self.options.catch_up_from.is_some() && from < now - LONG_BACKFILL {
            tracing::warn!(
                "The catch-up start is {}: every start re-checks every call since then. Remove it once a \"The call log catch-up queued N calls\" line is followed by a \"Call log queue empty\" line.",
                shown(from)
            );
        }
    }

    /// Queues one window's calls. A window GoTo fails on is logged; what was queued before the
    /// failure stays queued.
    async fn queue_window(&self, start: DateTime<Utc>, end: DateTime<Utc>) -> usize {
        let mut queued = 0;
        let mut marker: Option<String> = None;
        for _ in 0..MAX_PAGES {
            let page = match self
                .goto
                .call_reports()
                .summaries_page(start, end, marker.as_deref())
                .await
            {
                Ok(page) => page,
                Err(error) => {
                    self.warn_of_a_skipped_window(&error, start, end);
                    return queued;
                }
            };
            for call in page.calls.into_iter().filter(|call| call.may_be_logged) {
                self.queue.add(call.id);
                queued += 1;
            }
            marker = page.next_page_marker;
            if marker.is_none() {
                return queued;
            }
        }
        let error = format!(
            "GoTo listed more than {MAX_PAGES} pages of calls from {} to {}",
            shown(start),
            shown(end)
        );
        self.warn_of_a_skipped_window(&error, start, end);
        queued
    }

    fn warn_of_a_skipped_window(
        &self,
        error: &dyn std::fmt::Display,
        start: DateTime<Utc>,
        end: DateTime<Utc>,
    ) {
        tracing::warn!(
            %error,
            "The call log catch-up skipped {} to {}; the next pass tries it again.",
            shown(start),
            shown(end)
        );
    }
}

fn shown(time: DateTime<Utc>) -> String {
    time.to_rfc3339_opts(SecondsFormat::Secs, true)
}
