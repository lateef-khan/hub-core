mod support;

use serde_json::json;
use support::{ACCOUNT_KEY, client, fixture, fixture_json, json_reply, mount_token};
use wiremock::matchers::{method, path, query_param};
use wiremock::{Mock, MockServer};

const RINGING_LINE: &str = "d3d10a08-2269-4872-a904-261c68494270";

async fn mount_voice_admin(server: &MockServer, extensions: String, numbers: String) {
    mount_token(server).await;
    for (route, body) in [("extensions", extensions), ("phone-numbers", numbers)] {
        Mock::given(method("GET"))
            .and(path(format!("/voice-admin/v1/{route}")))
            .and(query_param("accountKey", ACCOUNT_KEY))
            .and(query_param("pageSize", "100"))
            .respond_with(json_reply(200, body))
            .mount(server)
            .await;
    }
}

#[tokio::test]
async fn every_extension_number_of_the_account_is_listed() {
    let server = MockServer::start().await;
    mount_voice_admin(
        &server,
        fixture("voice_extensions"),
        fixture("voice_phone_numbers"),
    )
    .await;

    let numbers = client(&server)
        .voice_admin()
        .extension_numbers()
        .await
        .unwrap();

    assert_eq!(numbers.len(), 17);
    assert!(numbers.contains("0000"));
    assert!(numbers.contains("1004"));
}

#[tokio::test]
async fn each_company_line_is_matched_to_the_dial_plan_it_rings() {
    let server = MockServer::start().await;
    mount_voice_admin(
        &server,
        fixture("voice_extensions"),
        fixture("voice_phone_numbers"),
    )
    .await;

    let lines = client(&server).voice_admin().company_lines().await.unwrap();

    assert_eq!(lines["+12025550101"], "First Start");
    assert_eq!(lines["+12025550105"], "Second Start");
}

#[tokio::test]
async fn number_that_rings_a_person_has_no_dial_plan() {
    let mut extensions = fixture_json("voice_extensions");
    extensions["items"].as_array_mut().unwrap().push(json!({
        "id": "11111111-1111-4111-8111-111111111111",
        "name": "Test Person 9999",
        "type": "DIRECT_EXTENSION"
    }));
    let mut numbers = fixture_json("voice_phone_numbers");
    numbers["items"].as_array_mut().unwrap().push(json!({
        "number": "+19995550123",
        "routeTo": { "id": "11111111-1111-4111-8111-111111111111", "type": "EXTENSION" }
    }));
    let server = MockServer::start().await;
    mount_voice_admin(&server, extensions.to_string(), numbers.to_string()).await;

    let lines = client(&server).voice_admin().company_lines().await.unwrap();

    assert_eq!(lines.get("+19995550123"), None::<&String>);
    assert_eq!(lines["+12025550101"], "First Start");
}

#[tokio::test]
async fn line_is_matched_to_its_owners_email_through_the_user_key() {
    let server = MockServer::start().await;
    mount_token(&server).await;
    Mock::given(method("GET"))
        .and(path("/users/v1/users"))
        .and(query_param("accountKey", ACCOUNT_KEY))
        .respond_with(json_reply(200, fixture("users")))
        .expect(3)
        .mount(&server)
        .await;
    Mock::given(method("GET"))
        .and(path(format!("/admin/rest/v1/accounts/{ACCOUNT_KEY}/users")))
        .and(query_param("attributes", "key,email"))
        .and(query_param("offset", "0"))
        .and(query_param("pageSize", "1000"))
        .respond_with(json_reply(200, fixture("admin_users")))
        .mount(&server)
        .await;

    let users = client(&server);
    let users = users.users();

    assert_eq!(
        users
            .line_owner_email(RINGING_LINE)
            .await
            .unwrap()
            .as_deref(),
        Some("dana@example.test")
    );
    assert_eq!(
        users
            .line_owner_email("a9770485-8b07-4b04-9086-4238d4484c03")
            .await
            .unwrap()
            .as_deref(),
        Some("sam@example.test")
    );
    assert_eq!(users.line_owner_email("not-a-line").await.unwrap(), None);
}

#[tokio::test]
async fn line_owners_name_the_line_its_extension_and_its_user() {
    let server = MockServer::start().await;
    mount_token(&server).await;
    Mock::given(method("GET"))
        .and(path("/users/v1/users"))
        .respond_with(json_reply(200, fixture("users")))
        .mount(&server)
        .await;

    let owners = client(&server).users().line_owners().await.unwrap();

    assert_eq!(owners[0].line_id, RINGING_LINE);
    assert_eq!(owners[0].extension, "8625");
    assert_eq!(owners[0].user_key, "2029402004371069196");
    assert_eq!(owners[0].name.as_deref(), Some("Test Person 1"));
    assert_eq!(owners.len(), 2);
}

#[tokio::test]
async fn every_call_queue_is_listed_with_its_name_and_extension() {
    let server = MockServer::start().await;
    mount_token(&server).await;
    Mock::given(method("GET"))
        .and(path("/voice-admin/v1/call-queues"))
        .and(query_param("accountKey", ACCOUNT_KEY))
        .and(query_param("pageSize", "100"))
        .respond_with(json_reply(200, fixture("voice_call_queues")))
        .mount(&server)
        .await;

    let queues = client(&server).voice_admin().call_queues().await.unwrap();

    assert_eq!(queues.len(), 2);
    assert_eq!(queues[1].name.as_deref(), Some("Service - Premium"));
    assert_eq!(queues[1].extension_number.as_deref(), Some("1106"));
    assert_eq!(queues[1].kind.as_deref(), Some("BASIC"));
}

#[tokio::test]
async fn each_company_number_is_listed_with_its_own_name() {
    let server = MockServer::start().await;
    mount_voice_admin(
        &server,
        fixture("voice_extensions"),
        fixture("voice_phone_numbers"),
    )
    .await;

    let numbers = client(&server).voice_admin().phone_numbers().await.unwrap();

    let brand = numbers
        .iter()
        .find(|number| number.number.as_deref() == Some("+12025550111"))
        .unwrap();
    assert_eq!(brand.name.as_deref(), Some("BRAND"));
    assert_eq!(
        brand.route_id(),
        Some("524f64a0-5291-4778-8957-d09642b1253e")
    );
}
