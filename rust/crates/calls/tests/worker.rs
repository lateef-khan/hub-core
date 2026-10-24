mod support;

use std::sync::Arc;
use std::time::Duration;

use calls::call_log::{CallLog, CallLogCopier, CallLogOptions, CallLogQueue, PROGRESS_EVERY};
use support::{Logs, Reply, desk, goto_replaying, ok, recording_pause, replaying, status};

const ANSWERED: &str = "84dcee04-ba4d-33c5-b00b-c0e57599fa69";
const MENU_HANGUP: &str = "229bdd49-32b1-3180-8e2e-6ccf051f388d";

async fn worker(
    chatwoot: Vec<Reply>,
    goto: Vec<Reply>,
    calls: &[&str],
) -> (Arc<CallLog>, wiremock::MockServer, wiremock::MockServer) {
    let chatwoot = replaying(chatwoot).await;
    let (goto_server, goto) = goto_replaying(goto).await;
    let queue = Arc::new(CallLogQueue::new());
    for call in calls {
        queue.add((*call).to_owned());
    }
    let copier = CallLogCopier::new(
        goto.clone(),
        support::company_lines(&goto),
        desk(&chatwoot),
        CallLogOptions {
            report_waits: vec![Duration::ZERO],
            resolve_waits: vec![Duration::ZERO],
            ..CallLogOptions::default()
        },
        recording_pause().0,
    );
    (Arc::new(CallLog::new(queue, copier)), chatwoot, goto_server)
}

fn info_lines(logs: &Logs) -> Vec<String> {
    logs.lines()
        .into_iter()
        .filter_map(|line| line.trim_start().strip_prefix("INFO ").map(str::to_owned))
        .collect()
}

fn assert_no_personal_data(logs: &Logs) {
    for line in logs.lines() {
        assert!(!line.contains('+'), "{line}");
        assert!(!line.contains("Test Person"), "{line}");
        assert!(!line.contains("PROBE CALLER"), "{line}");
    }
}

/// Runs the worker until a line it logs satisfies `until`.
async fn run_until(log: Arc<CallLog>, logs: &Logs, until: impl Fn(&str) -> bool) {
    let task = tokio::spawn(async move { log.run().await });
    logs.until(until).await;
    assert!(!task.is_finished());
    task.abort();
}

#[tokio::test]
async fn a_call_that_chatwoot_refuses_is_logged_and_the_next_call_still_runs() {
    let (logs, _guard) = Logs::capture();
    let (log, _chatwoot, _goto) = worker(
        vec![
            ok("message_search_none"),
            status(403),
            ok("message_search_none"),
        ],
        vec![ok("report_answered"), ok("report_menu_hangup")],
        &[ANSWERED, MENU_HANGUP],
    )
    .await;

    run_until(log, &logs, |line| {
        line.contains(&format!("Call log Skipped for call {MENU_HANGUP}."))
    })
    .await;

    assert!(
        logs.lines()
            .iter()
            .any(|line| line.contains(&format!("Call log failed on call {ANSWERED}.")))
    );
}

#[tokio::test]
async fn when_no_call_is_waiting_one_line_gives_the_totals_and_nothing_else_does() {
    let (logs, _guard) = Logs::capture();
    let (log, _chatwoot, _goto) = worker(
        (0..3).map(|_| ok("message_search_none")).collect(),
        (0..3).map(|_| ok("report_menu_hangup")).collect(),
        &[MENU_HANGUP, MENU_HANGUP, MENU_HANGUP],
    )
    .await;

    run_until(log, &logs, |line| line.contains("Call log queue empty")).await;

    assert_eq!(
        info_lines(&logs),
        [
            "Call log queue empty: 3 processed (0 copied, 0 already copied, 3 skipped, 0 not ready, 0 failed)."
        ]
    );
    assert_no_personal_data(&logs);
}

#[tokio::test]
async fn every_five_hundredth_call_logs_progress_with_the_calls_still_waiting() {
    let (logs, _guard) = Logs::capture();
    let total = PROGRESS_EVERY + 1;
    let (log, _chatwoot, _goto) = worker(
        (0..total).map(|_| ok("message_search_none")).collect(),
        (0..total).map(|_| ok("report_menu_hangup")).collect(),
        &vec![MENU_HANGUP; total],
    )
    .await;

    run_until(log, &logs, |line| line.contains("Call log queue empty")).await;

    assert_eq!(
        info_lines(&logs),
        [
            format!(
                "Call log progress: {PROGRESS_EVERY} processed (0 copied, 0 already copied, {PROGRESS_EVERY} skipped, 0 not ready, 0 failed), 1 waiting."
            ),
            format!(
                "Call log queue empty: {total} processed (0 copied, 0 already copied, {total} skipped, 0 not ready, 0 failed)."
            ),
        ]
    );
    assert_no_personal_data(&logs);
}
