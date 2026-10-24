mod support;

use std::sync::Arc;
use std::sync::atomic::{AtomicUsize, Ordering};
use std::time::Duration;

use calls::Clock;
use calls::call_log::{CallLogCatchUp, CallLogOptions, CallLogQueue};
use chrono::{DateTime, TimeDelta, Utc};
use goto::GoToClient;
use support::{Logs, Reply, goto_replaying, lines, ok, status};

const SUMMARIES: &str =
    "GET /call-events-report/v1/report-summaries?accountKey=1234567890123456789";

fn now() -> DateTime<Utc> {
    "2026-09-30T15:05:00Z".parse().unwrap()
}

fn fixed_clock() -> Clock {
    Arc::new(now)
}

fn catch_up(
    goto: &GoToClient,
    queue: &Arc<CallLogQueue>,
    options: CallLogOptions,
    clock: Clock,
) -> CallLogCatchUp {
    CallLogCatchUp::new(goto.clone(), queue.clone(), options, clock)
}

async fn queued(queue: &CallLogQueue, count: usize) -> Vec<String> {
    let mut calls = Vec::new();
    for _ in 0..count {
        calls.push(
            tokio::time::timeout(Duration::from_secs(5), queue.next())
                .await
                .unwrap(),
        );
    }
    calls
}

/// The query as sent: the colons of a time are escaped.
fn window(start: &str, end: &str) -> String {
    let (start, end) = (start.replace(':', "%3A"), end.replace(':', "%3A"));
    format!("{SUMMARIES}&startTime={start}&endTime={end}&pageSize=1000")
}

#[tokio::test]
async fn every_call_worth_a_report_on_every_page_is_queued_in_order() {
    let (server, goto) = goto_replaying(vec![
        ok("report_summaries_page1"),
        ok("report_summaries_page2"),
    ])
    .await;
    let queue = Arc::new(CallLogQueue::new());
    let options = CallLogOptions {
        catch_up_from: Some(now() - TimeDelta::minutes(5)),
        ..CallLogOptions::default()
    };

    let count = catch_up(&goto, &queue, options, fixed_clock())
        .run_once()
        .await;

    assert_eq!(count, 5);
    assert_eq!(
        queued(&queue, 5).await,
        [
            "702e4d82-c7e6-30a0-90f0-ce7eaf8f9b4f",
            "c877ee77-0a08-37cf-873a-7ea644e35398",
            "371a4e39-5919-3ff1-9ccd-12c647413bd7",
            "2597f380-a5b5-3023-9a3c-10eea86df80f",
            "310d5126-4983-3288-b054-a5412f03b37b",
        ]
    );
    let first = window("2026-09-30T15:00:00.000Z", "2026-09-30T15:05:00.000Z");
    assert_eq!(
        lines(&server).await,
        [first.clone(), format!("{first}&pageMarker=page-2")]
    );
}

#[tokio::test]
async fn with_no_start_set_it_walks_the_window_one_day_at_a_time_oldest_first() {
    let (server, goto) = goto_replaying(vec![
        ok("report_summaries_page2"),
        ok("report_summaries_page2"),
    ])
    .await;
    let options = CallLogOptions {
        catch_up_window: Duration::from_secs(30 * 3600),
        ..CallLogOptions::default()
    };

    catch_up(
        &goto,
        &Arc::new(CallLogQueue::new()),
        options,
        fixed_clock(),
    )
    .run_once()
    .await;

    assert_eq!(
        lines(&server).await,
        [
            window("2026-09-29T09:05:00.000Z", "2026-09-30T09:05:00.000Z"),
            window("2026-09-30T09:05:00.000Z", "2026-09-30T15:05:00.000Z"),
        ]
    );
}

#[tokio::test]
async fn by_default_it_runs_at_start_and_again_every_pass_each_time_looking_back_two_hours() {
    let (server, goto) = goto_replaying(vec![
        ok("report_summaries_page2"),
        ok("report_summaries_page2"),
    ])
    .await;
    let passes = Arc::new(AtomicUsize::new(0));
    // Each pass finds the clock ten minutes later than the one before.
    let clock: Clock = {
        let passes = passes.clone();
        Arc::new(move || {
            now() + TimeDelta::minutes(10 * passes.fetch_add(1, Ordering::SeqCst) as i64)
        })
    };
    let options = CallLogOptions {
        catch_up_every: Duration::from_millis(20),
        ..CallLogOptions::default()
    };
    let catch_up = catch_up(&goto, &Arc::new(CallLogQueue::new()), options, clock);

    let _ = tokio::time::timeout(Duration::from_millis(300), catch_up.run()).await;

    let seen = lines(&server).await;
    assert_eq!(
        seen[..2],
        [
            window("2026-09-30T13:05:00.000Z", "2026-09-30T15:05:00.000Z"),
            window("2026-09-30T13:15:00.000Z", "2026-09-30T15:15:00.000Z"),
        ]
    );
}

#[tokio::test]
async fn only_the_first_pass_starts_at_the_set_start_the_next_one_looks_back_the_window() {
    let (server, goto) = goto_replaying(vec![
        ok("report_summaries_page2"),
        ok("report_summaries_page2"),
    ])
    .await;
    let options = CallLogOptions {
        catch_up_from: Some(now() - TimeDelta::minutes(5)),
        catch_up_window: Duration::from_secs(3600),
        ..CallLogOptions::default()
    };
    let catch_up = catch_up(
        &goto,
        &Arc::new(CallLogQueue::new()),
        options,
        fixed_clock(),
    );

    catch_up.run_once().await;
    catch_up.run_once().await;

    assert_eq!(
        lines(&server).await,
        [
            window("2026-09-30T15:00:00.000Z", "2026-09-30T15:05:00.000Z"),
            window("2026-09-30T14:05:00.000Z", "2026-09-30T15:05:00.000Z"),
        ]
    );
}

#[tokio::test]
async fn a_page_marker_that_never_runs_out_stops_at_the_cap_with_a_warning_and_the_ids_so_far_queued()
 {
    let (logs, _guard) = Logs::capture();
    let (server, goto) =
        goto_replaying((0..60).map(|_| ok("report_summaries_page1")).collect()).await;
    let queue = Arc::new(CallLogQueue::new());
    let options = CallLogOptions {
        catch_up_from: Some(now() - TimeDelta::minutes(5)),
        ..CallLogOptions::default()
    };

    let count = catch_up(&goto, &queue, options, fixed_clock())
        .run_once()
        .await;

    assert_eq!(lines(&server).await.len(), 50);
    assert_eq!(count, 150);
    assert_eq!(queue.waiting(), 150);
    assert_eq!(
        queued(&queue, 3).await,
        [
            "702e4d82-c7e6-30a0-90f0-ce7eaf8f9b4f",
            "c877ee77-0a08-37cf-873a-7ea644e35398",
            "371a4e39-5919-3ff1-9ccd-12c647413bd7",
        ]
    );
    let warning = logs
        .lines()
        .into_iter()
        .find(|line| line.contains("The call log catch-up skipped"))
        .unwrap();
    assert!(warning.contains("2026-09-30T15:00:00Z to 2026-09-30T15:05:00Z"));
    assert!(warning.contains(
        "GoTo listed more than 50 pages of calls from 2026-09-30T15:00:00Z to 2026-09-30T15:05:00Z"
    ));
}

#[tokio::test]
async fn a_window_that_fails_is_skipped_with_a_warning_and_the_next_one_is_still_queued() {
    let (logs, _guard) = Logs::capture();
    let first_day = now() - TimeDelta::hours(30);
    let (server, goto) = goto_replaying(vec![status(403), ok("report_summaries_page2")]).await;
    let queue = Arc::new(CallLogQueue::new());
    let options = CallLogOptions {
        catch_up_from: Some(first_day),
        ..CallLogOptions::default()
    };

    let count = catch_up(&goto, &queue, options, fixed_clock())
        .run_once()
        .await;

    assert_eq!(count, 2);
    assert_eq!(
        lines(&server).await[1],
        window("2026-09-30T09:05:00.000Z", "2026-09-30T15:05:00.000Z")
    );
    assert_eq!(
        queued(&queue, 2).await,
        [
            "2597f380-a5b5-3023-9a3c-10eea86df80f",
            "310d5126-4983-3288-b054-a5412f03b37b"
        ]
    );
    assert!(logs.lines().iter().any(|line| line.contains(
        "The call log catch-up skipped 2026-09-29T09:05:00Z to 2026-09-30T09:05:00Z; the next pass tries it again."
    )));
}

#[tokio::test]
async fn a_start_more_than_a_week_back_warns_that_every_start_rechecks_it_all() {
    let (logs, _guard) = Logs::capture();
    let replies: Vec<Reply> = (0..8).map(|_| ok("report_summaries_page2")).collect();
    let (_server, goto) = goto_replaying(replies).await;
    let options = CallLogOptions {
        catch_up_from: Some(now() - TimeDelta::days(8)),
        ..CallLogOptions::default()
    };

    catch_up(
        &goto,
        &Arc::new(CallLogQueue::new()),
        options,
        fixed_clock(),
    )
    .run_once()
    .await;

    assert!(logs.lines().iter().any(|line| line.contains(
        "The catch-up start is 2026-09-22T15:05:00Z: every start re-checks every call since then. Remove it once a \"The call log catch-up queued N calls\" line is followed by a \"Call log queue empty\" line."
    )));
}
