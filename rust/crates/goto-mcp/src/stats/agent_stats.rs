use std::collections::{BTreeMap, HashMap, HashSet};

use chrono::{DateTime, Utc};

use super::{AgentTally, REPORT_READS_PER_ASK, Stats, StatsError, wanted};
use crate::queue_cache::MissedRing;
use crate::tools::{AgentStatsAnswer, AgentStatsAsk};
use crate::utils::local_days::day_range;
use crate::utils::missed_rings::missed_rings;

/// The longest range of `agent_stats`: GoTo gives one day of agent states per request, and its
/// Contact Center reports allow about ten requests a minute.
const LONGEST_AGENT_DAYS: i64 = 14;

impl Stats {
    pub async fn agent_stats(&self, ask: AgentStatsAsk) -> Result<AgentStatsAnswer, StatsError> {
        let (start, end) = day_range(&ask.from, &ask.to, self.zone).map_err(StatsError::Ask)?;
        self.check_range(start, end, LONGEST_AGENT_DAYS)?;
        let statuses = self.read_agent_statuses(start, end).await?;
        let visits = self.read_queue_callers(start, end).await?;

        let mut notes = vec![
            "These are the numbers of GoTo's Agent performance board, from its Contact Center Analytics. Missed rings come from each queue call's detailed report.".to_owned(),
            "Talk time holds the time on hold: GoTo's agent history does not split them.".to_owned(),
        ];
        let mut calls: Vec<(String, DateTime<Utc>)> = Vec::new();
        for visit in &visits {
            for id in &visit.conversation_space_ids {
                if let Some(started) = visit.start_time
                    && !calls.iter().any(|(seen, _)| seen == id)
                {
                    calls.push((id.clone(), started));
                }
            }
        }
        let missed = self.missed_rings(&calls, &mut notes).await?;

        let agent = wanted(ask.agent.as_deref());
        let fits = |name: &str| agent.is_none_or(|agent| name.eq_ignore_ascii_case(agent));
        let mut tallies: BTreeMap<String, AgentTally> = BTreeMap::new();
        let mut seen = HashSet::new();
        for status in &statuses {
            let Some(name) = status.agent_name.as_deref().map(str::trim) else {
                continue;
            };
            if !fits(name) {
                continue;
            }
            let tally = tallies.entry(name.to_owned()).or_default();
            tally.add_queue(status);
            let key = (
                status.agent_id.as_deref().unwrap_or(name),
                status.superstate,
                status.substate.as_deref(),
                status.start_time,
            );
            if seen.insert(key) {
                tally.add_state(status);
            }
        }
        for ring in &missed {
            if fits(ring.line.trim()) {
                tallies
                    .entry(ring.line.trim().to_owned())
                    .or_default()
                    .add_missed_ring(ring);
            }
        }

        if end > (self.clock)() {
            notes.push("The range runs past now: a state still going counts up to now.".into());
        }
        Ok(AgentStatsAnswer {
            time_zone: self.zone.name().into(),
            rows: tallies
                .into_iter()
                .map(|(name, tally)| tally.row(name))
                .collect(),
            notes,
        })
    }

    /// The missed rings of every call of `calls`: from the cache, else from each call's detailed
    /// report, at most [`REPORT_READS_PER_ASK`] of them. A report read is kept in the cache.
    async fn missed_rings(
        &self,
        calls: &[(String, DateTime<Utc>)],
        notes: &mut Vec<String>,
    ) -> Result<Vec<MissedRing>, StatsError> {
        let ids: Vec<String> = calls.iter().map(|(id, _)| id.clone()).collect();
        let mut keeping = self.cache.as_ref();
        let mut rings: HashMap<String, Vec<MissedRing>> = match &self.cache {
            Some(cache) => match cache.missed_rings(&ids).await {
                Ok(rings) => rings,
                Err(error) => {
                    tracing::warn!(%error, "the queue cache did not answer");
                    notes.push(format!("The queue cache did not answer: {error}."));
                    keeping = None;
                    HashMap::new()
                }
            },
            None => HashMap::new(),
        };

        let (mut read, mut not_ready, mut not_read, mut unreadable) = (0, 0, 0, 0);
        for (id, started) in calls {
            if rings.contains_key(id) {
                continue;
            }
            if read == REPORT_READS_PER_ASK {
                not_read += 1;
                continue;
            }
            read += 1;
            self.limiter.until_ready().await;
            let report = match self.goto.call_reports().get(id).await {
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
            let missed = missed_rings(&report);
            if let Some(cache) = keeping
                && let Err(error) = cache.keep_missed_rings(id, *started, &missed).await
            {
                tracing::warn!(%error, "the queue cache could not keep a call");
                notes.push(format!(
                    "The queue cache did not keep the calls read now: {error}."
                ));
                keeping = None;
            }
            rings.insert(id.clone(), missed);
        }
        if not_read > 0 {
            notes.push(format!("Missed rings leave out {not_read} of {} queue calls: one ask reads at most {REPORT_READS_PER_ASK} call reports from GoTo. Ask again to read more of them.", calls.len()));
        }
        if not_ready > 0 {
            notes.push(format!(
                "GoTo had no report yet for {not_ready} queue calls, so their missed rings are not counted."
            ));
        }
        if unreadable > 0 {
            notes.push(format!(
                "GoTo sent a report that could not be read for {unreadable} queue calls, so their missed rings are not counted."
            ));
        }
        Ok(rings.into_values().flatten().collect())
    }
}
