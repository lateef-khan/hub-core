use chrono::{DateTime, TimeDelta, Utc};
use goto::models::{CallReport, LineLeg};

use crate::queue_cache::MissedRing;

/// Rings that end this close together are one moment in GoTo's report.
const SAME_MOMENT: TimeDelta = TimeDelta::seconds(1);

/// The rings of `report` that GoTo counts as missed ring attempts: a line rang and never
/// answered, and the ring did not stop because another line answered or the caller hung up.
/// <https://support.goto.com/connect/help/what-do-the-reporting-terms-mean>
pub(crate) fn missed_rings(report: &CallReport) -> Vec<MissedRing> {
    let near = |a: DateTime<Utc>, b: DateTime<Utc>| (a - b).abs() <= SAME_MOMENT;
    let taken_by_another = |leg: &LineLeg| {
        report.lines.iter().any(|other| {
            !std::ptr::eq(other, leg) && other.connected.is_some_and(|at| near(at, leg.ended))
        })
    };
    let caller_hung_up = |leg: &LineLeg| report.queue_abandoned && near(report.ended, leg.ended);

    report
        .lines
        .iter()
        .filter(|leg| leg.connected.is_none() && !taken_by_another(leg) && !caller_hung_up(leg))
        .filter_map(|leg| {
            let rang = leg.ringing?;
            Some(MissedRing {
                line: leg.name.clone(),
                extension: leg.extension.clone(),
                rang,
                ring_ms: u64::try_from((leg.ended - rang).num_milliseconds()).unwrap_or(0),
            })
        })
        .collect()
}

#[cfg(test)]
mod tests {
    use serde_json::Value;

    use super::*;

    /// Reports of 2026-12-09, names and numbers replaced; the expected rings are GoTo's
    /// missed ring export of that day.
    fn report(id: &str) -> CallReport {
        let reports: Value = serde_json::from_str(
            &std::fs::read_to_string(concat!(
                env!("CARGO_MANIFEST_DIR"),
                "/../goto/tests/fixtures/cc_call_reports.json"
            ))
            .unwrap(),
        )
        .unwrap();
        CallReport::from_json(&reports[id].to_string()).unwrap()
    }

    fn ring(line: &str, extension: &str, rang: &str, ring_ms: u64) -> MissedRing {
        MissedRing {
            line: line.into(),
            extension: extension.into(),
            rang: rang.parse().unwrap(),
            ring_ms,
        }
    }

    #[test]
    fn a_ring_all_that_rang_out_is_missed_by_each_line_and_the_rings_the_caller_hung_up_on_are_not()
    {
        assert_eq!(
            missed_rings(&report("780b13d9-53f2-540b-81fa-6eaf426ea328")),
            [
                ring("Casey Morgan", "7123", "2026-12-09T18:10:15.456Z", 30_006),
                ring("Parker Lane", "7129", "2026-12-09T18:10:15.459Z", 30_004),
                ring("Harper Quinn", "7117", "2026-12-09T18:10:15.461Z", 30_002),
            ]
        );
    }

    #[test]
    fn a_ring_all_that_another_line_answered_is_missed_by_nobody() {
        assert_eq!(
            missed_rings(&report("b02d4f83-9700-595b-94aa-ff488d605677")),
            []
        );
    }

    #[test]
    fn a_ring_cut_short_by_the_queue_s_time_limit_is_still_missed() {
        assert_eq!(
            missed_rings(&report("0f2eee71-aedd-5c75-9450-3a9dcebafc40")),
            [
                ring("Morgan Blake", "7133", "2026-12-09T17:17:10.647Z", 30_001),
                ring("Morgan Blake", "7133", "2026-12-09T17:17:40.927Z", 30_002),
                ring("Morgan Blake", "7133", "2026-12-09T17:18:11.360Z", 30_002),
                ring("Morgan Blake", "7133", "2026-12-09T17:18:41.544Z", 30_001),
            ]
        );
    }

    #[test]
    fn a_declined_ring_is_missed_and_the_call_goes_on_to_the_next_agent() {
        assert_eq!(
            missed_rings(&report("35a74243-ed4b-5b65-b7d2-68268046604f")),
            [ring(
                "Kendall Price",
                "7125",
                "2026-12-09T19:52:23.678Z",
                152
            )]
        );
    }
}
