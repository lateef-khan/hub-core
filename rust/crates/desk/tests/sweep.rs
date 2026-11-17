mod support;

use secrecy::SecretString;
use std::time::Duration;

use desk::sweep::Sweep;
use desk::{ErpClient, ErpError};
use serde_json::json;
use support::*;
use url::Url;
use wiremock::matchers::{header, method, path, query_param};
use wiremock::{Mock, MockServer, ResponseTemplate};

fn sweep(chatwoot: &MockServer, erp: &MockServer) -> Sweep {
    Sweep::new(
        members(chatwoot),
        ErpClient::new(
            Url::parse(&erp.uri()).unwrap(),
            "api-key",
            &SecretString::from("api-secret"),
        )
        .unwrap(),
        ROLE.to_owned().into(),
    )
}

/// ERPNext's `User` document as `GET api/resource/User/<name>` answers.
fn erp_user(enabled: u8, roles: &[&str]) -> String {
    json!({"data": {
        "name": "ignored",
        "enabled": enabled,
        "roles": roles.iter().map(|role| json!({"role": role, "parent": "ignored"})).collect::<Vec<_>>(),
    }})
    .to_string()
}

/// ERPNext finds the user whose email is `email`, named `name`, and answers its document.
async fn mount_erp_user_named(erp: &MockServer, email: &str, name: &str, answer: ResponseTemplate) {
    Mock::given(method("GET"))
        .and(path("/api/resource/User"))
        .and(query_param(
            "filters",
            json!([["email", "=", email]]).to_string(),
        ))
        .and(query_param("fields", r#"["name"]"#))
        .and(header("authorization", "token api-key:api-secret"))
        .respond_with(json_reply(
            200,
            json!({"data": [{"name": name}]}).to_string(),
        ))
        .mount(erp)
        .await;
    Mock::given(method("GET"))
        .and(path(format!("/api/resource/User/{name}")))
        .and(header("authorization", "token api-key:api-secret"))
        .respond_with(answer)
        .mount(erp)
        .await;
}

/// The usual case: the user's name is the email it was made with.
async fn mount_erp_user(erp: &MockServer, email: &str, answer: ResponseTemplate) {
    mount_erp_user_named(erp, email, email, answer).await;
}

/// ERPNext has no user with the email `email`.
async fn mount_no_erp_user(erp: &MockServer, email: &str) {
    Mock::given(method("GET"))
        .and(path("/api/resource/User"))
        .and(query_param(
            "filters",
            json!([["email", "=", email]]).to_string(),
        ))
        .respond_with(json_reply(200, json!({"data": []}).to_string()))
        .mount(erp)
        .await;
}

/// The Chatwoot account holds the administrator 1 and the linked agents 2 and 3.
async fn chatwoot_with_two_linked_agents() -> MockServer {
    let chatwoot = MockServer::start().await;
    mount_agents(&chatwoot, agents(&[(2, PAT, true), (3, SAM, true)])).await;
    Mock::given(method("PATCH"))
        .and(wiremock::matchers::path_regex(
            r"^/platform/api/v1/users/\d+$",
        ))
        .respond_with(json_reply(200, fixture("platform_user_created")))
        .mount(&chatwoot)
        .await;
    Mock::given(method("DELETE"))
        .and(path(platform("accounts/2/account_users")))
        .respond_with(ResponseTemplate::new(200))
        .mount(&chatwoot)
        .await;
    chatwoot
}

async fn erp_calls(erp: &MockServer) -> Vec<String> {
    erp.received_requests()
        .await
        .unwrap()
        .iter()
        .map(|request| request.url.path().to_owned())
        .collect()
}

#[tokio::test]
async fn a_person_who_still_holds_the_role_is_left_in_and_the_administrator_nobody_linked_is_never_checked()
 {
    let chatwoot = chatwoot_with_two_linked_agents().await;
    let erp = MockServer::start().await;
    mount_erp_user(&erp, PAT, json_reply(200, erp_user(1, &[ROLE]))).await;
    mount_erp_user(
        &erp,
        SAM,
        json_reply(200, erp_user(1, &[ROLE, "Sales User"])),
    )
    .await;

    let removed = sweep(&chatwoot, &erp).run_once().await.unwrap();

    assert_eq!(removed, Vec::<u64>::new());
    assert_eq!(
        erp_calls(&erp).await,
        vec![
            "/api/resource/User".to_owned(),
            format!("/api/resource/User/{PAT}"),
            "/api/resource/User".to_owned(),
            format!("/api/resource/User/{SAM}"),
        ]
    );
}

#[tokio::test]
async fn sweep_removes_user_whose_erp_user_is_off() {
    let chatwoot = chatwoot_with_two_linked_agents().await;
    let erp = MockServer::start().await;
    mount_erp_user(&erp, PAT, json_reply(200, erp_user(1, &[ROLE]))).await;
    mount_erp_user(&erp, SAM, json_reply(200, erp_user(0, &[ROLE]))).await;

    let removed = sweep(&chatwoot, &erp).run_once().await.unwrap();

    assert_eq!(removed, vec![3]);
    assert_eq!(
        bodies(&chatwoot, "DELETE", &platform("accounts/2/account_users")).await,
        vec![json!({"user_id": 3})]
    );
    // Marked not ready first, with the ERPNext user kept, so a failed leave is tried again.
    assert_eq!(
        bodies(&chatwoot, "PATCH", &platform("users/3")).await,
        vec![json!({"custom_attributes": {"hub_erp_user": SAM, "hub_desk_ready": false}})]
    );
    let order: Vec<_> = calls(&chatwoot)
        .await
        .into_iter()
        .map(|call| call.0)
        .collect();
    assert_eq!(order, ["GET", "PATCH", "DELETE"]);
}

#[tokio::test]
async fn a_user_erpnext_does_not_know_and_a_user_who_lost_the_role_both_leave() {
    let chatwoot = chatwoot_with_two_linked_agents().await;
    let erp = MockServer::start().await;
    mount_erp_user(&erp, PAT, json_reply(200, erp_user(1, &["Sales User"]))).await;
    mount_no_erp_user(&erp, SAM).await;

    let removed = sweep(&chatwoot, &erp).run_once().await.unwrap();

    assert_eq!(removed, vec![2, 3]);
}

#[tokio::test]
async fn a_person_whose_erpnext_user_is_not_named_after_their_email_is_left_in() {
    let chatwoot = chatwoot_with_two_linked_agents().await;
    let erp = MockServer::start().await;
    mount_erp_user_named(
        &erp,
        PAT,
        "Administrator",
        json_reply(200, erp_user(1, &[ROLE])),
    )
    .await;
    mount_erp_user_named(
        &erp,
        SAM,
        "old.address@example.test",
        json_reply(200, erp_user(1, &[ROLE])),
    )
    .await;

    let removed = sweep(&chatwoot, &erp).run_once().await.unwrap();

    assert_eq!(removed, Vec::<u64>::new());
}

#[tokio::test]
async fn when_erpnext_cannot_answer_nobody_is_taken_out() {
    let chatwoot = chatwoot_with_two_linked_agents().await;
    let erp = MockServer::start().await;
    Mock::given(method("GET"))
        .respond_with(ResponseTemplate::new(500))
        .mount(&erp)
        .await;

    let removed = sweep(&chatwoot, &erp).run_once().await.unwrap();

    assert_eq!(removed, Vec::<u64>::new());
    let methods: Vec<_> = calls(&chatwoot)
        .await
        .into_iter()
        .map(|call| call.0)
        .collect();
    assert_eq!(methods, ["GET"]);
}

#[tokio::test]
async fn a_remove_that_fails_is_tried_again_at_the_next_pass_because_the_user_is_still_a_member() {
    let chatwoot = MockServer::start().await;
    mount_agents(&chatwoot, agents(&[(2, PAT, true), (3, SAM, true)])).await;
    Mock::given(method("PATCH"))
        .respond_with(json_reply(200, fixture("platform_user_created")))
        .mount(&chatwoot)
        .await;
    Mock::given(method("DELETE"))
        .and(path(platform("accounts/2/account_users")))
        .respond_with(ResponseTemplate::new(500))
        .up_to_n_times(1)
        .mount(&chatwoot)
        .await;
    Mock::given(method("DELETE"))
        .and(path(platform("accounts/2/account_users")))
        .respond_with(ResponseTemplate::new(200))
        .mount(&chatwoot)
        .await;
    let erp = MockServer::start().await;
    mount_erp_user(&erp, PAT, json_reply(200, erp_user(1, &[ROLE]))).await;
    mount_erp_user(&erp, SAM, json_reply(200, erp_user(0, &[ROLE]))).await;
    let sweep = sweep(&chatwoot, &erp);

    assert_eq!(sweep.run_once().await.unwrap(), Vec::<u64>::new());
    assert_eq!(sweep.run_once().await.unwrap(), vec![3]);
}

#[tokio::test]
async fn the_timed_sweep_runs_when_it_starts() {
    let chatwoot = chatwoot_with_two_linked_agents().await;
    let erp = MockServer::start().await;
    mount_erp_user(&erp, PAT, json_reply(200, erp_user(1, &[ROLE]))).await;
    mount_erp_user(&erp, SAM, json_reply(200, erp_user(0, &[ROLE]))).await;
    let sweep = sweep(&chatwoot, &erp);
    let inboxes = desk_inboxes(&chatwoot, &members(&chatwoot), "");

    let running =
        tokio::spawn(async move { sweep.run_every(Duration::from_secs(3600), &inboxes).await });

    let mut removed = Vec::new();
    for _ in 0..200 {
        removed = bodies(&chatwoot, "DELETE", &platform("accounts/2/account_users")).await;
        if !removed.is_empty() {
            break;
        }
        tokio::time::sleep(Duration::from_millis(10)).await;
    }
    running.abort();
    assert_eq!(removed, vec![json!({"user_id": 3})]);
}

#[tokio::test]
async fn erp_user_reads_the_enabled_flag_and_the_roles() {
    let erp = MockServer::start().await;
    mount_erp_user(
        &erp,
        PAT,
        json_reply(200, erp_user(1, &[ROLE, "Sales User"])),
    )
    .await;
    let client = ErpClient::new(
        Url::parse(&erp.uri()).unwrap(),
        "api-key",
        &SecretString::from("api-secret"),
    )
    .unwrap();

    let user = client.user(PAT).await.unwrap().unwrap();

    assert!(user.enabled);
    assert_eq!(user.roles, [ROLE, "Sales User"]);
}

#[tokio::test]
async fn erp_user_keeps_the_status_of_a_refusal() {
    let erp = MockServer::start().await;
    Mock::given(method("GET"))
        .respond_with(ResponseTemplate::new(403))
        .mount(&erp)
        .await;
    let client = ErpClient::new(
        Url::parse(&erp.uri()).unwrap(),
        "api-key",
        &SecretString::from("api-secret"),
    )
    .unwrap();

    let error = client.user(PAT).await.unwrap_err();

    assert!(matches!(error, ErpError::Api { status: 403 }));
}
