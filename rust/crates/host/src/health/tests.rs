use serde_json::json;

use super::{FeatureStatus, Health, JobStatus};

#[test]
fn health_json_names_the_missing_variable() {
    let health = Health::default();
    health.set_feature("desk", FeatureStatus::off("X is not set".into()));

    let report = serde_json::to_value(health.report()).unwrap();

    assert_eq!(
        report["features"]["desk"],
        json!({ "state": "off", "reason": "X is not set" })
    );
}

#[test]
fn a_feature_that_is_off_makes_the_status_degraded() {
    let health = Health::default();
    health.set_feature("kb", FeatureStatus::running());
    health.set_feature("desk", FeatureStatus::off("X is not set".into()));

    assert_eq!(
        serde_json::to_value(health.report()).unwrap()["status"],
        "degraded"
    );
}

#[test]
fn a_start_that_failed_says_when_it_is_tried_again() {
    let health = Health::default();
    health.set_feature(
        "phone",
        FeatureStatus::start_failed("GoTo did not answer".into(), 3, 40),
    );

    let report = serde_json::to_value(health.report()).unwrap();

    assert_eq!(
        report["features"]["phone"],
        json!({
            "state": "starting",
            "reason": "GoTo did not answer",
            "tries": 3,
            "next_try_seconds": 40
        })
    );
}

#[test]
fn a_job_that_panicked_shows_its_restarts_and_the_panic() {
    let health = Health::default();
    health.set_job("desk.sweep", JobStatus::restarting(2, Some("boom".into())));

    let report = serde_json::to_value(health.report()).unwrap();

    assert_eq!(
        report["jobs"]["desk.sweep"],
        json!({ "state": "restarting", "restarts": 2, "last_panic": "boom" })
    );
}

#[test]
fn a_running_feature_shows_its_note() {
    let health = Health::default();
    health.set_feature(
        "phone",
        FeatureStatus::running_with_note(Some("fallback models are off".into())),
    );

    let report = serde_json::to_value(health.report()).unwrap();

    assert_eq!(
        report["features"]["phone"],
        json!({ "state": "running", "note": "fallback models are off" })
    );
}
