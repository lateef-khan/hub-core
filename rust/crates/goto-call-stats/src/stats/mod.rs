//! The work behind the tools: GoTo's call list read in 31-day windows, its Contact Center
//! reports, and the counting.

mod agent_stats;
mod agent_tally;
mod call_tally;
mod contact_center_reports;
mod queue_caller_tally;
mod queue_callers;
mod queue_tally;
mod stats_error;
mod summary_call;

use std::collections::{HashMap, HashSet};
use std::sync::Arc;

use calls::Clock;
use chrono::{DateTime, Months, NaiveDate, NaiveTime, TimeDelta, Timelike, Utc};
use chrono_tz::Tz;
use goto::models::ConversationScope;
use goto::{GoToClient, SummaryFilters};
use itertools::Itertools;

use crate::directory::Directory;
use crate::limiter::Limiter;
use crate::queue_cache::{QueueCache, QueueVisit};
use crate::tools::{
    CallGroupBy, CallStatsAnswer, CallStatsAsk, CallStatsRow, Direction, ListCallsAnswer,
    ListCallsAsk, ListedCall, PhoneDirectory, QueueGroupBy, QueueStatsAnswer, QueueStatsAsk,
    QueueStatsRow,
};
use crate::utils::call_groups::call_groups;
use crate::utils::local_days::{day_range, local_moment, moment};
use crate::utils::masked_number::masked_number;
use crate::utils::missed_rings::missed_rings;
use crate::utils::numbers::rounded;
use crate::utils::windows::windows;

pub(crate) use agent_tally::AgentTally;
pub(crate) use call_tally::CallTally;
pub(crate) use queue_caller_tally::QueueCallerTally;
pub(crate) use queue_tally::QueueTally;
pub use stats_error::StatsError;
pub(crate) use summary_call::SummaryCall;

/// The longest range of `call_stats`, `queue_stats` and `queue_callers`, so one ask stays near
/// 100 GoTo requests.
const LONGEST_REPORT_DAYS: i64 = 92;
/// The longest range of `list_calls`.
const LONGEST_LIST_DAYS: i64 = 7;
/// GoTo keeps call reports for 13 months.
pub const HISTORY_MONTHS: u32 = 13;
/// A stop for a page marker that never runs out: 50,000 calls per window.
const MAX_PAGES: usize = 50;
/// The most detailed reports one `queue_stats` ask reads from GoTo, about a minute at 5 a
/// second. The background job fills the cache with the rest of the recent calls.
const REPORT_READS_PER_ASK: usize = 300;
/// GoTo lists a call only once it ends, and the call log waits up to two and a half minutes
/// for a late report; this much of the newest calls may still be missing.
const RECENT: TimeDelta = TimeDelta::minutes(15);
/// GoTo lists a call by when it ended and this feature counts it by when it started, so a range
/// is read this much past its end to find the calls that started in it and ended after it.
const LONGEST_CALL: TimeDelta = TimeDelta::hours(12);

const TALK_NOTE: &str = "Talk time runs from when GoTo answered the call to its end. GoTo's phone system answers an inbound call at once, so on an inbound call it also holds the time in the menu and the queue.";

/// The calls of a range, and what could not be read.
#[derive(Debug, Default)]
struct CallList {
    calls: Vec<SummaryCall>,
    windows: usize,
    /// Windows that held more pages than the stop allows.
    cut_windows: usize,
    /// Items GoTo listed without an id, a start or a direction this feature reads.
    unreadable: usize,
}

/// The counting behind the tools.
#[derive(Clone)]
pub struct Stats {
    goto: GoToClient,
    limiter: Arc<Limiter>,
    contact_center_limiter: Arc<Limiter>,
    directory: Arc<Directory>,
    cache: Option<QueueCache>,
    zone: Tz,
    clock: Clock,
}

impl std::fmt::Debug for Stats {
    fn fmt(&self, formatter: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        formatter
            .debug_struct("Stats")
            .field("zone", &self.zone)
            .field("cache", &self.cache.is_some())
            .finish_non_exhaustive()
    }
}

impl Stats {
    pub fn new(goto: GoToClient, cache: Option<QueueCache>, zone: Tz, clock: Clock) -> Self {
        let limiter = Arc::new(crate::limiter::limiter());
        Self {
            directory: Arc::new(Directory::new(goto.clone(), limiter.clone())),
            goto,
            limiter,
            contact_center_limiter: Arc::new(crate::limiter::contact_center_limiter()),
            cache,
            zone,
            clock,
        }
    }

    pub async fn call_stats(&self, ask: CallStatsAsk) -> Result<CallStatsAnswer, StatsError> {
        let (start, end) = day_range(&ask.from, &ask.to, self.zone).map_err(StatsError::Ask)?;
        self.check_range(start, end, LONGEST_REPORT_DAYS)?;
        let mut notes = Vec::new();
        let directory = if ask.company_line.is_some() || ask.group_by == CallGroupBy::CompanyLine {
            self.directory_or_note(&mut notes).await
        } else {
            None
        };
        let lines = company_numbers(ask.company_line.as_deref(), directory.as_deref())?;

        let scope = (!ask.include_internal).then_some(ConversationScope::External);
        let list = self.read_calls(start, end, scope).await?;

        let counted: Vec<&SummaryCall> = list
            .calls
            .iter()
            .filter(|call| {
                ask.direction.lets_in(call.direction)
                    && fits_user(call, ask.user.as_deref())
                    && fits_lines(call, lines.as_deref())
            })
            .collect();
        let rows = counted
            .iter()
            .flat_map(|call| {
                call_groups(call, ask.group_by, self.zone, directory.as_deref())
                    .into_iter()
                    .map(move |group| (group, *call))
            })
            .into_group_map()
            .into_iter()
            .sorted_by(|(a, _), (b, _)| a.cmp(b))
            .map(|((_, group), calls)| CallStatsRow {
                group,
                counts: calls.into_iter().collect::<CallTally>().counts(),
            })
            .collect();

        notes.extend(self.list_notes(&list, end));
        if !ask.include_internal {
            notes.push("Staff-to-staff calls are left out.".into());
        }
        if ask.group_by == CallGroupBy::User {
            notes.push("A call that two staff lines took counts in the row of each, so the rows can add up to more than the totals. A call no staff line took is in the row \"no staff line\".".into());
        }
        notes.push(TALK_NOTE.into());
        Ok(CallStatsAnswer {
            time_zone: self.zone.name().into(),
            rows,
            totals: counted.into_iter().collect::<CallTally>().counts(),
            notes,
        })
    }

    pub async fn queue_stats(&self, ask: QueueStatsAsk) -> Result<QueueStatsAnswer, StatsError> {
        let (start, end) = day_range(&ask.from, &ask.to, self.zone).map_err(StatsError::Ask)?;
        self.check_range(start, end, LONGEST_REPORT_DAYS)?;
        let list = self
            .read_calls(start, end, Some(ConversationScope::External))
            .await?;
        let inbound: Vec<&SummaryCall> = list
            .calls
            .iter()
            .filter(|call| call.direction == Direction::Inbound)
            .collect();

        let mut notes = self.list_notes(&list, end);
        let visits = self.queue_visits(&inbound, &mut notes).await?;

        let wanted = ask
            .queue
            .as_deref()
            .map(str::trim)
            .filter(|wanted| !wanted.is_empty());
        let rows = inbound
            .iter()
            .flat_map(|call| {
                let local = call.created.with_timezone(&self.zone);
                let period = match ask.group_by {
                    QueueGroupBy::Queue => None,
                    QueueGroupBy::QueueDay => Some((0, local.format("%Y-%m-%d").to_string())),
                    QueueGroupBy::QueueHour => {
                        Some((local.hour(), format!("{:02}:00", local.hour())))
                    }
                };
                visits
                    .get(&call.id)
                    .into_iter()
                    .flatten()
                    .map(move |visit| ((visit.name().to_owned(), period.clone()), visit))
            })
            .filter(|(_, visit)| {
                wanted.is_none_or(|wanted| {
                    visit.name().eq_ignore_ascii_case(wanted)
                        || visit.queue_id.as_deref() == Some(wanted)
                })
            })
            .into_group_map()
            .into_iter()
            .sorted_by(|(a, _), (b, _)| a.cmp(b))
            .map(|((queue, period), visits)| QueueStatsRow {
                queue,
                period: period.map(|(_, name)| name),
                counts: visits.into_iter().collect::<QueueTally>().counts(),
            })
            .collect();

        notes.push("A call that went through two queues counts in each. Only inbound calls from outside the company are read.".into());
        Ok(QueueStatsAnswer {
            time_zone: self.zone.name().into(),
            rows,
            notes,
        })
    }

    pub async fn list_calls(&self, ask: ListCallsAsk) -> Result<ListCallsAnswer, StatsError> {
        let start = moment(&ask.from, "from", self.zone, false).map_err(StatsError::Ask)?;
        let end = moment(&ask.to, "to", self.zone, true).map_err(StatsError::Ask)?;
        if end <= start {
            return Err(StatsError::Ask("to must be after from.".into()));
        }
        self.check_range(start, end, LONGEST_LIST_DAYS)?;
        let (offset, limit) = paging(ask.limit, ask.cursor.as_deref())?;

        let mut notes = Vec::new();
        let directory = self.directory_or_note(&mut notes).await;
        let lines = company_numbers(ask.company_line.as_deref(), directory.as_deref())?;
        let list = self
            .read_calls(start, end, Some(ConversationScope::External))
            .await?;

        let mut calls: Vec<&SummaryCall> = list
            .calls
            .iter()
            .filter(|call| {
                ask.direction.lets_in(call.direction)
                    && ask.outcome.is_none_or(|outcome| call.outcome == outcome)
                    && fits_user(call, ask.user.as_deref())
                    && fits_lines(call, lines.as_deref())
            })
            .collect();
        calls.sort_by(|a, b| b.created.cmp(&a.created).then(a.id.cmp(&b.id)));
        let matching = calls.len();
        let page: Vec<&SummaryCall> = calls.into_iter().skip(offset).take(limit).collect();

        let ids: Vec<String> = page.iter().map(|call| call.id.clone()).collect();
        let visits = self
            .cached_visits(&ids, &mut notes)
            .await
            .unwrap_or_default();
        if self.cache.is_some() {
            notes.push(
                "queue and wait_seconds are empty for a call the queue cache has not read yet."
                    .into(),
            );
        } else {
            notes.push("So queue and wait_seconds are empty.".into());
        }

        notes.extend(self.list_notes(&list, end));
        notes.push("Only calls with a party outside the company are listed. The party outside shows only its last 4 digits.".into());
        notes.push(TALK_NOTE.into());
        let next = offset + page.len();
        Ok(ListCallsAnswer {
            time_zone: self.zone.name().into(),
            calls: page
                .into_iter()
                .map(|call| self.listed(call, directory.as_deref(), visits.get(&call.id)))
                .collect(),
            matching: u32::try_from(matching).unwrap_or(u32::MAX),
            next_cursor: (next < matching).then(|| next.to_string()),
            notes,
        })
    }

    pub async fn phone_directory(&self) -> Result<PhoneDirectory, StatsError> {
        Ok(PhoneDirectory::clone(&*self.directory.get().await?))
    }

    /// Fills the cache with the queues of the inbound calls between `start` and `end` it does
    /// not hold yet.
    pub async fn fill_cache(
        &self,
        start: DateTime<Utc>,
        end: DateTime<Utc>,
    ) -> Result<(), StatsError> {
        let list = self
            .read_calls(start, end, Some(ConversationScope::External))
            .await?;
        let inbound: Vec<&SummaryCall> = list
            .calls
            .iter()
            .filter(|call| call.direction == Direction::Inbound)
            .collect();
        self.queue_visits(&inbound, &mut Vec::new()).await?;
        Ok(())
    }

    fn listed(
        &self,
        call: &SummaryCall,
        directory: Option<&PhoneDirectory>,
        visits: Option<&Vec<QueueVisit>>,
    ) -> ListedCall {
        let queues: Vec<&str> = visits.into_iter().flatten().map(QueueVisit::name).collect();
        let wait: Option<u64> =
            visits.and_then(|visits| visits.iter().filter_map(|visit| visit.wait_ms).sum1());
        ListedCall {
            id: call.id.clone(),
            started: call.created.with_timezone(&self.zone).to_rfc3339(),
            direction: call.direction,
            outcome: call.outcome,
            company_line: call.company_number.as_ref().map(|number| {
                directory
                    .and_then(|directory| directory.company_line(number))
                    .map_or_else(|| number.clone(), |line| line.label())
            }),
            staff: call.staff.clone(),
            queue: (!queues.is_empty()).then(|| queues.join(", ")),
            wait_seconds: wait
                .and_then(|millis| u32::try_from(millis).ok())
                .map(|millis| rounded(f64::from(millis) / 1000.0, 1)),
            talk_seconds: call.talk_seconds,
            outside_number_masked: masked_number(call.outside_number.as_deref()),
        }
    }

    /// The queues of every call of `calls`: from the cache, else from each call's detailed report,
    /// at most [`REPORT_READS_PER_ASK`] of them. A report read is kept in the cache.
    async fn queue_visits(
        &self,
        calls: &[&SummaryCall],
        notes: &mut Vec<String>,
    ) -> Result<HashMap<String, Vec<QueueVisit>>, StatsError> {
        let cached = self.cached_visits(&ids(calls), notes).await;
        if cached.is_none() {
            notes.push("So every call's report is read from GoTo, which is slow.".into());
        }
        let mut keeping = self.cache.as_ref().filter(|_| cached.is_some());
        let mut visits = cached.unwrap_or_default();
        let (mut read, mut not_ready, mut not_read, mut unreadable) = (0, 0, 0, 0);
        let missing: Vec<&SummaryCall> = calls
            .iter()
            .copied()
            .filter(|call| !visits.contains_key(&call.id))
            .collect();
        for call in missing {
            if read == REPORT_READS_PER_ASK {
                not_read += 1;
                continue;
            }
            read += 1;
            self.limiter.until_ready().await;
            let report = match self.goto.call_reports().get(&call.id).await {
                Ok(Some(report)) => report,
                Ok(None) => {
                    not_ready += 1;
                    continue;
                }
                Err(error @ (goto::Error::Malformed(_) | goto::Error::Json(_))) => {
                    tracing::warn!(%error, "GoTo sent a call report that could not be read");
                    unreadable += 1;
                    continue;
                }
                Err(error) => return Err(error.into()),
            };
            let call_visits: Vec<QueueVisit> = report.queues.iter().map(QueueVisit::from).collect();
            if let Some(cache) = keeping
                && let Err(error) = keep_report(cache, call, &call_visits, &report).await
            {
                tracing::warn!(%error, "the queue cache could not keep a call");
                notes.push(format!(
                    "The queue cache did not keep the calls read now: {error}."
                ));
                keeping = None;
            }
            visits.insert(call.id.clone(), call_visits);
        }
        if not_read > 0 {
            notes.push(format!("{not_read} of {} inbound calls were not counted: one ask reads at most {REPORT_READS_PER_ASK} call reports from GoTo. Ask again to read more of them.", calls.len()));
        }
        if not_ready > 0 {
            notes.push(format!(
                "GoTo had no report yet for {not_ready} calls, so they are not counted."
            ));
        }
        if unreadable > 0 {
            notes.push(format!(
                "GoTo sent a report that could not be read for {unreadable} calls, so they are not counted."
            ));
        }
        Ok(visits)
    }

    /// The queues the cache holds for `ids`; `None`, and the reason in `notes`, when there is
    /// no cache or it does not answer.
    async fn cached_visits(
        &self,
        ids: &[String],
        notes: &mut Vec<String>,
    ) -> Option<HashMap<String, Vec<QueueVisit>>> {
        let Some(cache) = &self.cache else {
            notes.push(
                "The queue cache is off (OPENWEBUI_GOTO_CALL_STATS_DATABASE_URL is not set)."
                    .into(),
            );
            return None;
        };
        match cache.visits(ids).await {
            Ok(visits) => Some(visits),
            Err(error) => {
                tracing::warn!(%error, "the queue cache did not answer");
                notes.push(format!("The queue cache did not answer: {error}."));
                None
            }
        }
    }

    /// Every call that started between `start` and `end`, each once, read in windows of at most
    /// 31 days.
    async fn read_calls(
        &self,
        start: DateTime<Utc>,
        end: DateTime<Utc>,
        scope: Option<ConversationScope>,
    ) -> Result<CallList, goto::Error> {
        let filters = SummaryFilters { scope };
        let mut list = CallList::default();
        let read_end = (end + LONGEST_CALL).min((self.clock)()).max(end);
        for (from, to) in windows(start, read_end) {
            list.windows += 1;
            self.read_window(from, to, &filters, &mut list).await?;
        }
        let mut seen = HashSet::new();
        list.calls
            .retain(|call| (start..end).contains(&call.created) && seen.insert(call.id.clone()));
        Ok(list)
    }

    /// Reads the pages of one window into `list`, at most `MAX_PAGES` of them.
    async fn read_window(
        &self,
        from: DateTime<Utc>,
        to: DateTime<Utc>,
        filters: &SummaryFilters,
        list: &mut CallList,
    ) -> Result<(), goto::Error> {
        let mut marker: Option<String> = None;
        for _ in 0..MAX_PAGES {
            self.limiter.until_ready().await;
            let page = self
                .goto
                .call_reports()
                .summary_items_page(from, to, filters, marker.as_deref())
                .await?;
            for item in &page.items {
                match SummaryCall::from_item(item) {
                    Some(call) => list.calls.push(call),
                    None => list.unreadable += 1,
                }
            }
            marker = page.next_page_marker;
            if marker.is_none() {
                return Ok(());
            }
        }
        list.cut_windows += 1;
        Ok(())
    }

    async fn directory_or_note(&self, notes: &mut Vec<String>) -> Option<Arc<PhoneDirectory>> {
        match self.directory.get().await {
            Ok(directory) => Some(directory),
            Err(error) => {
                tracing::warn!(%error, "the phone directory could not be read");
                notes.push(format!("The phone directory could not be read ({error}), so company lines show only their numbers."));
                None
            }
        }
    }

    /// Refuses a range longer than `longest_days`, or one that starts before GoTo's history.
    /// An hour of slack lets a range hold a day the clocks go back.
    fn check_range(
        &self,
        start: DateTime<Utc>,
        end: DateTime<Utc>,
        longest_days: i64,
    ) -> Result<(), StatsError> {
        if end - start > TimeDelta::days(longest_days) + TimeDelta::hours(1) {
            return Err(StatsError::Ask(format!(
                "The range may be at most {longest_days} days. Ask for it in parts."
            )));
        }
        let oldest = history_start((self.clock)());
        if start < oldest {
            return Err(StatsError::Ask(format!(
                "GoTo keeps calls for {HISTORY_MONTHS} months, so from must be on or after {}.",
                first_whole_day(oldest, self.zone).format("%Y-%m-%d")
            )));
        }
        Ok(())
    }

    fn list_notes(&self, list: &CallList, end: DateTime<Utc>) -> Vec<String> {
        let mut notes = Vec::new();
        if list.windows > 1 {
            notes.push(format!(
                "GoTo gives at most 31 days per ask, so the range was read in {} parts.",
                list.windows
            ));
        }
        if list.cut_windows > 0 {
            notes.push(format!("GoTo listed more than {} calls in {} parts of the range, and the calls past that are not counted. Ask for shorter ranges.", MAX_PAGES * 1000, list.cut_windows));
        }
        if list.unreadable > 0 {
            notes.push(format!(
                "{} calls GoTo listed could not be read and are left out.",
                list.unreadable
            ));
        }
        if end > (self.clock)() - RECENT {
            notes.push("Calls of the last 15 minutes may still be missing: GoTo lists a call only once it ends.".into());
        }
        notes
    }
}

/// The oldest moment GoTo still has calls for.
pub fn history_start(now: DateTime<Utc>) -> DateTime<Utc> {
    now.checked_sub_months(Months::new(HISTORY_MONTHS))
        .unwrap_or(now)
}

/// The first local day that starts on or after `oldest`.
fn first_whole_day(oldest: DateTime<Utc>, zone: Tz) -> NaiveDate {
    let day = oldest.with_timezone(&zone).date_naive();
    if local_moment(day.and_time(NaiveTime::MIN), zone) >= oldest {
        day
    } else {
        day.succ_opt().unwrap_or(day)
    }
}

/// Keeps what a call's report says about its queues, and its missed rings when it went through
/// one.
async fn keep_report(
    cache: &QueueCache,
    call: &SummaryCall,
    visits: &[QueueVisit],
    report: &goto::models::CallReport,
) -> Result<(), crate::queue_cache::CacheError> {
    cache.keep(&call.id, call.created, visits).await?;
    if !visits.is_empty() {
        cache
            .keep_missed_rings(&call.id, call.created, &missed_rings(report))
            .await?;
    }
    Ok(())
}

/// Where a listed page starts and how long it is, from an ask's `cursor` and `limit`.
fn paging(limit: Option<u32>, cursor: Option<&str>) -> Result<(usize, usize), StatsError> {
    let limit = usize::try_from(limit.unwrap_or(50).clamp(1, 200)).unwrap_or(50);
    let offset = match cursor.map(str::trim) {
        None | Some("") => 0,
        Some(cursor) => cursor.parse::<usize>().map_err(|_| {
            StatsError::Ask("cursor must be the next_cursor of an earlier answer.".into())
        })?,
    };
    Ok((offset, limit))
}

/// A filter an ask gave, trimmed; `None` when it is blank.
fn wanted(text: Option<&str>) -> Option<&str> {
    text.map(str::trim).filter(|text| !text.is_empty())
}

fn ids(calls: &[&SummaryCall]) -> Vec<String> {
    calls.iter().map(|call| call.id.clone()).collect()
}

fn fits_user(call: &SummaryCall, user: Option<&str>) -> bool {
    user.map(str::trim)
        .filter(|user| !user.is_empty())
        .is_none_or(|user| call.staff.iter().any(|line| line.extension == user))
}

fn fits_lines(call: &SummaryCall, numbers: Option<&[String]>) -> bool {
    numbers.is_none_or(|numbers| {
        call.company_number
            .as_ref()
            .is_some_and(|number| numbers.contains(number))
    })
}

/// The company numbers `text` names: a number as it is, or every line the directory knows by that
/// name. `None` when no line is asked for.
fn company_numbers(
    text: Option<&str>,
    directory: Option<&PhoneDirectory>,
) -> Result<Option<Vec<String>>, StatsError> {
    let Some(text) = text.map(str::trim).filter(|text| !text.is_empty()) else {
        return Ok(None);
    };
    let numbers: Vec<String> = match directory {
        Some(directory) => directory
            .company_lines
            .iter()
            .filter(|line| line.is_called(text))
            .map(|line| line.number.clone())
            .collect(),
        None if text.starts_with('+') => vec![text.to_owned()],
        None => {
            return Err(StatsError::Ask(
                "The phone directory could not be read, so give the company line as its number, such as +12025550101.".into(),
            ));
        }
    };
    if numbers.is_empty() {
        return Err(StatsError::Ask(format!(
            "No company line is called {text:?}. phone_directory lists them."
        )));
    }
    Ok(Some(numbers))
}
