#![allow(dead_code)] // each test file uses part of this
//! A Chatwoot and an ERPNext that wiremock plays, and the program's parts wired to them.

use chatwoot::ChatwootClient;
use desk::members::Members;
use desk::{Alerts, DeskInboxes};
use inbox_file::InboxFile;
use secrecy::SecretString;
use serde_json::{Value, json};
use url::Url;
use wiremock::matchers::{method, path};
use wiremock::{Mock, MockServer, ResponseTemplate};

pub const ACCOUNT: u64 = 2;
pub const ADMIN_TOKEN: &str = "admin-token";
pub const PLATFORM_TOKEN: &str = "platform-token";
pub const USER_TOKEN: &str = "user-4-token";
pub const WEBSITE_INBOX: u64 = 1;
pub const PHONE_INBOX: u64 = 3;

pub const PAT: &str = "pat.example@example.test";
pub const NEWCOMER: &str = "alex.example@example.test";
pub const SAM: &str = "person2@example.test";
pub const ROLE: &str = "Desk Staff";

pub fn fixture(name: &str) -> String {
    std::fs::read_to_string(format!("tests/fixtures/{name}.json")).unwrap()
}

pub fn json_reply(status: u16, body: impl Into<String>) -> ResponseTemplate {
    ResponseTemplate::new(status).set_body_raw(body.into(), "application/json")
}

pub fn client(server: &MockServer) -> ChatwootClient {
    ChatwootClient::new(
        Url::parse(&server.uri()).unwrap(),
        ACCOUNT,
        SecretString::from(ADMIN_TOKEN),
        Some(SecretString::from(PLATFORM_TOKEN)),
    )
}

pub fn members(server: &MockServer) -> Members {
    let members = Members::new(client(server));
    members.set_inbox_ids(vec![WEBSITE_INBOX, PHONE_INBOX]);
    members
}

/// The desk's inboxes from an inbox file that lists `inbox_file`, put in by `members`.
pub fn desk_inboxes(server: &MockServer, members: &Members, inbox_file: &str) -> DeskInboxes {
    let folder = tempfile::tempdir().unwrap();
    let file = folder.path().join("inboxes.tsv");
    std::fs::write(&file, inbox_file).unwrap();

    DeskInboxes::new(
        InboxFile::read(&file).unwrap(),
        client(server),
        members.clone(),
    )
}

pub fn alerts(server: &MockServer) -> Alerts {
    Alerts::new(client(server))
}

/// The account's three members as Chatwoot lists them: the administrator 1, Pat as agent 2 and
/// agent 3. `linked` says, per member id, the ERPNext user and whether the member is ready.
pub fn agents(linked: &[(u64, &str, bool)]) -> String {
    let mut members: Vec<Value> = serde_json::from_str(&fixture("agents")).unwrap();
    for member in &mut members {
        let id = member["id"].as_u64().unwrap();
        if id == 2 {
            member["email"] = json!(PAT);
            member["name"] = json!("Pat Example");
        }
        if let Some((_, erp_user, ready)) = linked.iter().find(|(linked, _, _)| *linked == id) {
            member["custom_attributes"] =
                json!({ "hub_erp_user": erp_user, "hub_desk_ready": ready });
        }
    }
    Value::Array(members).to_string()
}

pub async fn mount_agents(server: &MockServer, body: String) {
    Mock::given(method("GET"))
        .and(path(format!("/api/v1/accounts/{ACCOUNT}/agents")))
        .respond_with(json_reply(200, body))
        .mount(server)
        .await;
}

pub fn account(route: &str) -> String {
    format!("/api/v1/accounts/{ACCOUNT}/{route}")
}

pub fn platform(route: &str) -> String {
    format!("/platform/api/v1/{route}")
}

/// What the server was asked, in order: method, path and the token the call carried.
pub async fn calls(server: &MockServer) -> Vec<(String, String, String)> {
    server
        .received_requests()
        .await
        .unwrap()
        .iter()
        .map(|request| {
            (
                request.method.to_string(),
                request.url.path().to_owned(),
                request
                    .headers
                    .get("api_access_token")
                    .map(|token| token.to_str().unwrap().to_owned())
                    .unwrap_or_default(),
            )
        })
        .collect()
}

pub async fn bodies(server: &MockServer, method_name: &str, route: &str) -> Vec<Value> {
    server
        .received_requests()
        .await
        .unwrap()
        .iter()
        .filter(|request| request.method.as_str() == method_name && request.url.path() == route)
        .map(|request| serde_json::from_slice(&request.body).unwrap())
        .collect()
}

/// Plays the calls that give a new user the alerts: the user's token, profile and
/// notification settings, as Chatwoot 4.18 answers them.
pub async fn mount_alerts_for_a_new_user(server: &MockServer, user_id: u64) {
    Mock::given(method("POST"))
        .and(path(platform(&format!("users/{user_id}/token"))))
        .respond_with(json_reply(200, fixture("user_token")))
        .mount(server)
        .await;
    Mock::given(method("GET"))
        .and(path("/api/v1/profile"))
        .respond_with(json_reply(200, fixture("profile_new_user")))
        .mount(server)
        .await;
    Mock::given(method("PUT"))
        .and(path("/api/v1/profile"))
        .respond_with(json_reply(200, fixture("profile_new_user")))
        .mount(server)
        .await;
    Mock::given(method("GET"))
        .and(path(account("notification_settings")))
        .respond_with(json_reply(200, fixture("notification_settings_default")))
        .mount(server)
        .await;
    Mock::given(method("PATCH"))
        .and(path(account("notification_settings")))
        .respond_with(json_reply(200, fixture("notification_settings_updated")))
        .mount(server)
        .await;
}

pub async fn mount_inbox_members(server: &MockServer) {
    Mock::given(method("POST"))
        .and(path(account("inbox_members")))
        .respond_with(json_reply(200, fixture("inbox_members")))
        .mount(server)
        .await;
}
