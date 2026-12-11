use std::sync::Arc;
use std::time::Duration;

use calls::Clock;
use chrono::{DateTime, TimeDelta, Utc};
use goto::GoToClient;
use hub_host::FeatureNote;
use tokio::time::{MissedTickBehavior, interval};

use crate::limiter::{Limiter, walk_limiter};
use crate::queue_cache::QueueCache;
use crate::stats::{Stats, StatsError, history_start};

/// The scopes the tools need from the GoTo key. The call log needs them too.
const NEEDED_SCOPES: [&str; 3] = ["cr.v1.read", "users.v1.lines.read", "voice-admin.v1.read"];

/// The scopes of GoTo's Contact Center reports, which only `queue_callers` and `agent_stats`
/// read. An account without the Contact Center licence goes without them.
const CONTACT_CENTER_SCOPES: [&str; 2] =
    ["queue-caller.v1.read", "cc-analytics.v1.agent-status.read"];

const EVERY: Duration = Duration::from_secs(600);

/// How far back each pass reads, like the call log's catch-up.
const LOOK_BACK: TimeDelta = TimeDelta::hours(2);

/// How far back the walk fills the cache: the longest range of `queue_stats`.
const WALK_DAYS: TimeDelta = TimeDelta::days(92);

/// How long the walk reads in each pass, so a pass ends before the next is due.
const WALK_BUDGET: TimeDelta = TimeDelta::minutes(5);

/// How long a finished walk rests before it starts again from the newest day, to fill what a
/// pass missed while GoTo or the database did not answer.
const WALK_REST: TimeDelta = TimeDelta::days(1);

/// Where the walk over older calls is: the end of the next day it fills, `None` to start from
/// the newest day.
#[derive(Debug, Default)]
struct Walk {
    next_end: Option<DateTime<Utc>>,
    rest_until: Option<DateTime<Utc>>,
}

/// The background job: every 10 minutes it checks the GoTo key's scopes, reads the queues of
/// the last two hours' calls into the cache, walks one day at a time back over the last 92 days
/// to fill the cache with older calls, and deletes the calls older than GoTo's history.
/// What is wrong shows in `/health`.
pub(crate) struct Keeper {
    pub(crate) goto: GoToClient,
    pub(crate) stats: Arc<Stats>,
    pub(crate) cache: Option<QueueCache>,
    pub(crate) note: FeatureNote,
    pub(crate) clock: Clock,
}

impl Keeper {
    pub(crate) async fn run(&self) {
        let mut ticker = interval(EVERY);
        ticker.set_missed_tick_behavior(MissedTickBehavior::Delay);
        let pace = walk_limiter();
        let mut walk = Walk::default();
        loop {
            ticker.tick().await;
            let problems = self.pass(&mut walk, &pace).await;
            self.note
                .set((!problems.is_empty()).then(|| problems.join("; ")));
        }
    }

    async fn pass(&self, walk: &mut Walk, pace: &Limiter) -> Vec<String> {
        let mut problems = Vec::new();
        match self.goto.granted_scopes().await {
            Ok(Some(granted)) => {
                let lacking = missing(&NEEDED_SCOPES, &granted);
                if !lacking.is_empty() {
                    problems.push(format!("the GoTo key lacks the scopes {lacking}"));
                }
                let lacking = missing(&CONTACT_CENTER_SCOPES, &granted);
                if !lacking.is_empty() {
                    problems.push(format!(
                        "queue_callers and agent_stats are off: the GoTo key lacks the scopes {lacking}"
                    ));
                }
            }
            Ok(None) => {}
            Err(error) => problems.push(format!("GoTo did not sign in: {error}")),
        }

        let Some(cache) = &self.cache else {
            problems
                .push("the queue cache is off: OPENWEBUI_GOTO_MCP_DATABASE_URL is not set".into());
            return problems;
        };
        if let Err(error) = cache.make_tables().await {
            problems.push(format!("the queue cache did not answer: {error}"));
            return problems;
        }
        let now = (self.clock)();
        if let Err(error) = self
            .stats
            .fill_cache(now - LOOK_BACK, now, DateTime::<Utc>::MAX_UTC, None)
            .await
        {
            problems.push(format!("the queue cache was not filled: {error}"));
        }
        if let Err(error) = self.walk_back(walk, pace, now).await {
            problems.push(format!(
                "the queue cache was not filled with older calls: {error}"
            ));
        }
        if let Err(error) = cache.forget_before(history_start(now)).await {
            problems.push(format!("the queue cache did not delete old calls: {error}"));
        }
        problems
    }

    /// Fills the cache one day at a time, newest first, for [`WALK_BUDGET`], each read paced by
    /// `pace`. A day not read to its end is read again in the next pass.
    async fn walk_back(
        &self,
        walk: &mut Walk,
        pace: &Limiter,
        now: DateTime<Utc>,
    ) -> Result<(), StatsError> {
        if walk.rest_until.is_some_and(|until| now < until) {
            return Ok(());
        }
        let oldest = now - WALK_DAYS;
        let deadline = now + WALK_BUDGET;
        let mut end = walk.next_end.unwrap_or(now - LOOK_BACK);
        while end > oldest && (self.clock)() < deadline {
            let start = (end - TimeDelta::days(1)).max(oldest);
            if !self
                .stats
                .fill_cache(start, end, deadline, Some(pace))
                .await?
            {
                break;
            }
            end = start;
            walk.next_end = Some(end);
        }
        if end <= oldest {
            *walk = Walk {
                next_end: None,
                rest_until: Some(now + WALK_REST),
            };
        }
        Ok(())
    }
}

/// The scopes of `needed` the key was not granted, separated by commas.
fn missing(needed: &[&str], granted: &[String]) -> String {
    needed
        .iter()
        .filter(|scope| !granted.iter().any(|granted| granted == *scope))
        .copied()
        .collect::<Vec<_>>()
        .join(", ")
}
