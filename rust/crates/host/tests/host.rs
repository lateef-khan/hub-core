use std::sync::Arc;
use std::sync::atomic::{AtomicU32, Ordering::SeqCst};
use std::time::Duration;

use axum::Router;
use axum::body::Body;
use axum::http::{Request, StatusCode};
use axum::routing::get;
use hub_host::{
    ChatRule, FeatureSlot, FeatureState, Host, HostContext, Job, JobState, Mount, StartError,
};
use tower::ServiceExt;

fn host() -> Host {
    Host::new(HostContext::default())
}

/// A feature that starts at once and gives the host this one job.
fn start_with(job: Job) -> impl Fn() -> std::future::Ready<Result<Mount, StartError>> + Send {
    move || {
        std::future::ready(Ok(Mount {
            jobs: vec![job.clone()],
            ..Mount::default()
        }))
    }
}

fn counter() -> Arc<AtomicU32> {
    Arc::new(AtomicU32::new(0))
}

#[tokio::test(start_paused = true)]
async fn a_job_that_panics_is_started_again() {
    let host = host();
    let runs = counter();
    let job = Job::forever("loop", {
        let runs = runs.clone();
        move || {
            let runs = runs.clone();
            async move {
                if runs.fetch_add(1, SeqCst) == 0 {
                    panic!("the first run fails");
                }
                std::future::pending::<()>().await;
            }
        }
    });
    host.start("demo", None, None, start_with(job));

    tokio::time::sleep(Duration::from_secs(5)).await;

    assert_eq!(runs.load(SeqCst), 2);
    let report = host.health().report();
    assert_eq!(report.jobs["demo.loop"].restarts, 1);
    assert_eq!(report.jobs["demo.loop"].state, JobState::Running);
}

#[tokio::test(start_paused = true)]
async fn a_once_job_that_returns_is_done_and_not_run_again() {
    let host = host();
    let runs = counter();
    let job = Job::once("backfill", {
        let runs = runs.clone();
        move || {
            let runs = runs.clone();
            async move {
                runs.fetch_add(1, SeqCst);
            }
        }
    });
    host.start("demo", None, None, start_with(job));

    tokio::time::sleep(Duration::from_secs(3600)).await;

    assert_eq!(runs.load(SeqCst), 1);
    assert_eq!(
        host.health().report().jobs["demo.backfill"].state,
        JobState::Done
    );
}

#[tokio::test(start_paused = true)]
async fn a_once_job_that_panics_is_run_again() {
    let host = host();
    let runs = counter();
    let job = Job::once("backfill", {
        let runs = runs.clone();
        move || {
            let runs = runs.clone();
            async move {
                if runs.fetch_add(1, SeqCst) == 0 {
                    panic!("the first run fails");
                }
            }
        }
    });
    host.start("demo", None, None, start_with(job));

    tokio::time::sleep(Duration::from_secs(5)).await;

    assert_eq!(runs.load(SeqCst), 2);
    assert_eq!(
        host.health().report().jobs["demo.backfill"].state,
        JobState::Done
    );
}

#[tokio::test(start_paused = true)]
async fn a_loop_that_returns_is_started_again() {
    let host = host();
    let runs = counter();
    let job = Job::forever("loop", {
        let runs = runs.clone();
        move || {
            let runs = runs.clone();
            async move {
                runs.fetch_add(1, SeqCst);
            }
        }
    });
    host.start("demo", None, None, start_with(job));

    tokio::time::sleep(Duration::from_secs(60)).await;

    assert!(runs.load(SeqCst) >= 3, "ran {} times", runs.load(SeqCst));
}

#[tokio::test(start_paused = true)]
async fn a_new_copy_starts_only_after_the_old_one_ended() {
    let host = host();
    let alive = counter();
    let most_alive = counter();
    let job = Job::forever("loop", {
        let (alive, most_alive) = (alive.clone(), most_alive.clone());
        move || {
            let (alive, most_alive) = (alive.clone(), most_alive.clone());
            async move {
                let now = alive.fetch_add(1, SeqCst) + 1;
                most_alive.fetch_max(now, SeqCst);
                tokio::time::sleep(Duration::from_secs(2)).await;
                alive.fetch_sub(1, SeqCst);
                panic!("ends after two seconds");
            }
        }
    });
    host.start("demo", None, None, start_with(job));

    tokio::time::sleep(Duration::from_secs(60)).await;

    assert_eq!(most_alive.load(SeqCst), 1);
    assert!(host.health().report().jobs["demo.loop"].restarts >= 3);
}

#[tokio::test(start_paused = true)]
async fn cancel_stops_restarts() {
    let ctx = HostContext::default();
    let host = Host::new(ctx.clone());
    let runs = counter();
    let job = Job::forever("loop", {
        let runs = runs.clone();
        move || {
            let runs = runs.clone();
            async move {
                runs.fetch_add(1, SeqCst);
                panic!("always fails");
            }
        }
    });
    host.start("demo", None, None, start_with(job));
    tokio::time::sleep(Duration::from_millis(100)).await;
    ctx.shutdown.cancel();
    let runs_at_stop = runs.load(SeqCst);

    tokio::time::sleep(Duration::from_secs(3600)).await;

    assert_eq!(runs.load(SeqCst), runs_at_stop);
}

#[tokio::test(start_paused = true)]
async fn a_start_that_fails_is_tried_again_until_it_works() {
    let host = host();
    let slot = FeatureSlot::new("demo", StatusCode::SERVICE_UNAVAILABLE);
    let app = Router::new().nest_service("/demo", slot.clone());
    let tries = counter();
    host.start("demo", None, Some(slot), {
        let tries = tries.clone();
        move || {
            let tries = tries.clone();
            async move {
                if tries.fetch_add(1, SeqCst) == 0 {
                    return Err(StartError::failed(std::io::Error::other(
                        "GoTo did not answer",
                    )));
                }
                Ok(Mount {
                    private: Some(Router::new().route("/hi", get(|| async { "hello" }))),
                    ..Mount::default()
                })
            }
        }
    });

    tokio::time::sleep(Duration::from_millis(1)).await;
    let waiting = host.health().report().features["demo"].clone();
    assert_eq!(waiting.state, FeatureState::Starting);
    assert_eq!(waiting.reason.as_deref(), Some("GoTo did not answer"));
    assert_eq!(waiting.tries, Some(1));
    assert_eq!(
        status(&app, "/demo/hi").await,
        StatusCode::SERVICE_UNAVAILABLE
    );

    tokio::time::sleep(Duration::from_secs(5)).await;

    assert_eq!(tries.load(SeqCst), 2);
    assert_eq!(
        host.health().report().features["demo"].state,
        FeatureState::Running
    );
    assert_eq!(status(&app, "/demo/hi").await, StatusCode::OK);
}

#[tokio::test(start_paused = true)]
async fn a_feature_with_a_missing_setting_is_off_and_is_not_started_again() {
    let host = host();
    let tries = counter();
    host.start("desk", None, None, {
        let tries = tries.clone();
        move || {
            tries.fetch_add(1, SeqCst);
            std::future::ready(Err(StartError::Off(
                "OPENWEBUI_DESK_CLIENT_SECRET is not set".into(),
            )))
        }
    });

    tokio::time::sleep(Duration::from_secs(3600)).await;

    assert_eq!(tries.load(SeqCst), 1);
    let desk = host.health().report().features["desk"].clone();
    assert_eq!(desk.state, FeatureState::Off);
    assert_eq!(
        desk.reason.as_deref(),
        Some("OPENWEBUI_DESK_CLIENT_SECRET is not set")
    );
}

#[tokio::test(start_paused = true)]
async fn a_start_that_panics_is_tried_again() {
    let host = host();
    let tries = counter();
    host.start("demo", None, None, {
        let tries = tries.clone();
        move || {
            let tries = tries.clone();
            async move {
                if tries.fetch_add(1, SeqCst) == 0 {
                    panic!("the first start fails");
                }
                Ok(Mount::default())
            }
        }
    });

    tokio::time::sleep(Duration::from_secs(5)).await;

    assert_eq!(tries.load(SeqCst), 2);
    assert_eq!(
        host.health().report().features["demo"].state,
        FeatureState::Running
    );
}

#[tokio::test(start_paused = true)]
async fn the_chat_rules_of_a_feature_that_started_are_kept() {
    let host = host();
    let rule = ChatRule {
        prefix: "chatwoot:",
        idle: Duration::from_secs(3600),
    };
    host.start("glue", None, None, {
        let rule = rule.clone();
        move || {
            std::future::ready(Ok(Mount {
                chat_rules: vec![rule.clone()],
                ..Mount::default()
            }))
        }
    });

    tokio::time::sleep(Duration::from_millis(1)).await;

    assert_eq!(host.chat_rules().all(), [rule]);
}

#[tokio::test]
async fn a_feature_kept_off_is_named_in_health() {
    let host = host();

    host.disable("calls", "it is listed in OPENWEBUI_HUB_OFF");

    let calls = host.health().report().features["calls"].clone();
    assert_eq!(calls.state, FeatureState::Disabled);
    assert_eq!(
        calls.reason.as_deref(),
        Some("it is listed in OPENWEBUI_HUB_OFF")
    );
}

async fn status(app: &Router, path: &str) -> StatusCode {
    app.clone()
        .oneshot(Request::get(path).body(Body::empty()).unwrap())
        .await
        .unwrap()
        .status()
}
