mod support;

use desk::backfill::Backfill;
use support::*;
use wiremock::matchers::{method, path};
use wiremock::{Mock, MockServer};

fn backfill(server: &MockServer) -> Backfill {
    Backfill::new(members(server), alerts(server))
}

/// Every user's token and profile, with a profile the program already turned the alerts on for.
async fn mount_applied_alerts(server: &MockServer) {
    Mock::given(method("POST"))
        .and(wiremock::matchers::path_regex(
            r"^/platform/api/v1/users/\d+/token$",
        ))
        .respond_with(json_reply(200, fixture("user_token")))
        .mount(server)
        .await;
    Mock::given(method("GET"))
        .and(path("/api/v1/profile"))
        .respond_with(json_reply(200, fixture("profile_alerts_applied")))
        .mount(server)
        .await;
}

// A user linked while there was one inbox is in the Phone inbox only; the pass puts them in the
// others too. User 1 is an administrator the program did not link, and user 3's link is not
// ready: neither is put in an inbox.
#[tokio::test]
async fn the_start_up_pass_adds_only_ready_users_to_the_inboxes_and_turns_every_members_alerts_on()
{
    let server = MockServer::start().await;
    mount_agents(&server, agents(&[(2, PAT, true), (3, SAM, false)])).await;
    mount_applied_alerts(&server).await;
    mount_inbox_members(&server).await;

    backfill(&server).run().await;

    assert_eq!(
        calls(&server).await,
        vec![
            ("GET".into(), account("agents"), ADMIN_TOKEN.into()),
            (
                "POST".into(),
                platform("users/1/token"),
                PLATFORM_TOKEN.into()
            ),
            ("GET".into(), "/api/v1/profile".into(), USER_TOKEN.into()),
            ("POST".into(), account("inbox_members"), ADMIN_TOKEN.into()),
            ("POST".into(), account("inbox_members"), ADMIN_TOKEN.into()),
            (
                "POST".into(),
                platform("users/2/token"),
                PLATFORM_TOKEN.into()
            ),
            ("GET".into(), "/api/v1/profile".into(), USER_TOKEN.into()),
            (
                "POST".into(),
                platform("users/3/token"),
                PLATFORM_TOKEN.into()
            ),
            ("GET".into(), "/api/v1/profile".into(), USER_TOKEN.into()),
        ]
    );
    assert_eq!(
        bodies(&server, "POST", &account("inbox_members")).await,
        vec![
            serde_json::json!({"inbox_id": CHAT_INBOX, "user_ids": [2]}),
            serde_json::json!({"inbox_id": PHONE_INBOX, "user_ids": [2]}),
        ]
    );
}

#[tokio::test]
async fn the_start_up_pass_goes_on_past_a_user_chatwoot_refuses() {
    let server = MockServer::start().await;
    mount_agents(&server, agents(&[(2, PAT, true), (3, SAM, true)])).await;
    Mock::given(wiremock::matchers::any())
        .respond_with(json_reply(401, "{}"))
        .mount(&server)
        .await;

    backfill(&server).run().await;

    assert_eq!(
        calls(&server).await,
        vec![
            ("GET".into(), account("agents"), ADMIN_TOKEN.into()),
            (
                "POST".into(),
                platform("users/1/token"),
                PLATFORM_TOKEN.into()
            ),
            ("POST".into(), account("inbox_members"), ADMIN_TOKEN.into()),
            (
                "POST".into(),
                platform("users/2/token"),
                PLATFORM_TOKEN.into()
            ),
            ("POST".into(), account("inbox_members"), ADMIN_TOKEN.into()),
            (
                "POST".into(),
                platform("users/3/token"),
                PLATFORM_TOKEN.into()
            ),
        ]
    );
}

// Chatwoot can be down while the program starts; the start goes on.
#[tokio::test]
async fn the_start_up_pass_never_stops_the_start() {
    let server = MockServer::start().await;
    Mock::given(wiremock::matchers::any())
        .respond_with(json_reply(401, "{}"))
        .mount(&server)
        .await;

    backfill(&server).run().await;

    assert_eq!(calls(&server).await.len(), 1);
}
