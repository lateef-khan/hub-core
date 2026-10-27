mod support;

use desk::Person;
use serde_json::json;
use support::*;
use wiremock::matchers::{method, path};
use wiremock::{Mock, MockServer};

fn pat() -> Person {
    Person {
        name: "Pat Example".into(),
        email: PAT.into(),
    }
}

/// Someone Chatwoot does not list yet.
fn newcomer() -> Person {
    Person {
        name: "Alex Example".into(),
        email: NEWCOMER.into(),
    }
}

async fn link(server: &MockServer) -> desk::LinkPerson {
    desk::LinkPerson::new(members(server), alerts(server))
}

async fn mount_user_calls(server: &MockServer, created_body: String, user_id: u64) {
    Mock::given(method("POST"))
        .and(path(platform("users")))
        .respond_with(json_reply(200, created_body))
        .mount(server)
        .await;
    Mock::given(method("POST"))
        .and(path(platform("accounts/2/account_users")))
        .respond_with(json_reply(200, fixture("account_user_created")))
        .mount(server)
        .await;
    Mock::given(method("PATCH"))
        .and(path(platform(&format!("users/{user_id}"))))
        .respond_with(json_reply(200, fixture("platform_user_created")))
        .mount(server)
        .await;
    mount_inbox_members(server).await;
}

/// The calls that make a user a member, in order, without the alerts, which have tests of their
/// own.
async fn setup_calls(server: &MockServer) -> Vec<(String, String)> {
    calls(server)
        .await
        .into_iter()
        .filter(|(_, route, _)| {
            !route.ends_with("/token")
                && !route.ends_with("/profile")
                && !route.ends_with("/notification_settings")
        })
        .map(|(method, route, _)| (method, route))
        .collect()
}

fn call(method: &str, route: String) -> (String, String) {
    (method.to_owned(), route)
}

#[tokio::test]
async fn a_fresh_person_gets_a_user_a_place_in_the_account_and_inboxes_and_ends_ready() {
    let server = MockServer::start().await;
    mount_agents(&server, agents(&[])).await;
    mount_user_calls(&server, fixture("platform_user_created"), 4).await;
    mount_alerts_for_a_new_user(&server, 4).await;

    let user_id = link(&server).await.run(&newcomer()).await.unwrap();

    assert_eq!(user_id, 4);
    assert_eq!(
        calls(&server).await,
        vec![
            ("GET".into(), account("agents"), ADMIN_TOKEN.into()),
            ("POST".into(), platform("users"), PLATFORM_TOKEN.into()),
            (
                "POST".into(),
                platform("accounts/2/account_users"),
                PLATFORM_TOKEN.into()
            ),
            ("POST".into(), account("inbox_members"), ADMIN_TOKEN.into()),
            ("POST".into(), account("inbox_members"), ADMIN_TOKEN.into()),
            (
                "POST".into(),
                platform("users/4/token"),
                PLATFORM_TOKEN.into()
            ),
            ("GET".into(), "/api/v1/profile".into(), USER_TOKEN.into()),
            (
                "GET".into(),
                account("notification_settings"),
                USER_TOKEN.into()
            ),
            (
                "PATCH".into(),
                account("notification_settings"),
                USER_TOKEN.into()
            ),
            ("PUT".into(), "/api/v1/profile".into(), USER_TOKEN.into()),
            ("PATCH".into(), platform("users/4"), PLATFORM_TOKEN.into()),
        ]
    );
    assert_eq!(
        bodies(&server, "PATCH", &platform("users/4")).await,
        vec![json!({"custom_attributes": {"hub_erp_user": NEWCOMER, "hub_desk_ready": true}})]
    );
}

// The alerts are worth having and not worth keeping a person out of for.
#[tokio::test]
async fn a_chatwoot_that_refuses_the_alerts_still_ends_ready() {
    let server = MockServer::start().await;
    mount_agents(&server, agents(&[])).await;
    mount_user_calls(&server, fixture("platform_user_created"), 4).await;
    Mock::given(method("POST"))
        .and(path(platform("users/4/token")))
        .respond_with(json_reply(401, "{}"))
        .mount(&server)
        .await;

    assert_eq!(link(&server).await.run(&newcomer()).await.unwrap(), 4);

    assert_eq!(
        bodies(&server, "PATCH", &platform("users/4")).await,
        vec![json!({"custom_attributes": {"hub_erp_user": NEWCOMER, "hub_desk_ready": true}})]
    );
}

// The adopted user is Chatwoot's administrator, id 1, which the agent list shows as one. Joining
// the account again would make it an agent, so that call must not happen.
#[tokio::test]
async fn an_email_already_in_chatwoot_is_adopted_and_keeps_its_administrator_role() {
    let server = MockServer::start().await;
    mount_agents(&server, agents(&[])).await;
    mount_user_calls(&server, fixture("platform_user_adopted"), 1).await;
    let admin = Person {
        name: "Admin".into(),
        email: "desk-admin@example.test".into(),
    };

    let user_id = link(&server).await.run(&admin).await.unwrap();

    assert_eq!(user_id, 1);
    assert_eq!(
        setup_calls(&server).await,
        vec![
            call("GET", account("agents")),
            call("POST", platform("users")),
            call("POST", account("inbox_members")),
            call("POST", account("inbox_members")),
            call("PATCH", platform("users/1")),
        ]
    );
}

// A user made earlier whose setup did not finish: Chatwoot answers the same user, and the
// steps after it are done.
#[tokio::test]
async fn a_half_done_link_resumes_at_the_account_without_a_second_user() {
    let server = MockServer::start().await;
    mount_agents(&server, agents(&[])).await;
    let made_before = fixture("platform_user_created").replace("\"id\": 4", "\"id\": 7");
    mount_user_calls(&server, made_before, 7).await;

    assert_eq!(link(&server).await.run(&newcomer()).await.unwrap(), 7);

    assert_eq!(
        setup_calls(&server).await,
        vec![
            call("GET", account("agents")),
            call("POST", platform("users")),
            call("POST", platform("accounts/2/account_users")),
            call("POST", account("inbox_members")),
            call("POST", account("inbox_members")),
            call("PATCH", platform("users/7")),
        ]
    );
    assert_eq!(
        bodies(&server, "POST", &platform("accounts/2/account_users")).await,
        vec![json!({"user_id": 7, "role": "agent"})]
    );
    assert_eq!(
        bodies(&server, "POST", &account("inbox_members")).await,
        vec![
            json!({"inbox_id": WEBSITE_INBOX, "user_ids": [7]}),
            json!({"inbox_id": PHONE_INBOX, "user_ids": [7]})
        ]
    );
}

#[tokio::test]
async fn a_ready_link_is_left_alone() {
    let server = MockServer::start().await;
    mount_agents(&server, agents(&[(2, PAT, true)])).await;

    let user_id = link(&server).await.run(&pat()).await.unwrap();

    assert_eq!(user_id, 2);
    assert_eq!(
        setup_calls(&server).await,
        vec![call("GET", account("agents"))]
    );
}

// A person the sweep took out of the account is a linked member no more: they are put back when
// they sign in again, with the role they hold now.
#[tokio::test]
async fn a_person_the_sweep_marked_not_ready_is_made_ready_again_without_a_second_account_join() {
    let server = MockServer::start().await;
    mount_agents(&server, agents(&[(2, PAT, false)])).await;
    let existing = fixture("platform_user_created").replace("\"id\": 4", "\"id\": 2");
    mount_user_calls(&server, existing, 2).await;

    assert_eq!(link(&server).await.run(&pat()).await.unwrap(), 2);

    assert_eq!(
        setup_calls(&server).await,
        vec![
            call("GET", account("agents")),
            call("POST", platform("users")),
            call("POST", account("inbox_members")),
            call("POST", account("inbox_members")),
            call("PATCH", platform("users/2")),
        ]
    );
    assert_eq!(
        bodies(&server, "PATCH", &platform("users/2")).await,
        vec![json!({"custom_attributes": {"hub_erp_user": PAT, "hub_desk_ready": true}})]
    );
}
