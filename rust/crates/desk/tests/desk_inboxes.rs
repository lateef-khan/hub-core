mod support;

use serde_json::Value;
use support::*;
use wiremock::matchers::{method, path};
use wiremock::{Mock, MockServer, ResponseTemplate};

/// Chatwoot's inboxes, as its inbox list answers.
const CHATWOOT_INBOXES: &str = r#"{"payload": [
    {"id": 1, "name": "Website", "channel_type": "Channel::WebWidget"}
]}"#;

/// The inboxes new staff are put in, as Chatwoot is asked to add the user 4 to them.
async fn inboxes_joined(chatwoot: &MockServer) -> Vec<u64> {
    chatwoot
        .received_requests()
        .await
        .unwrap()
        .iter()
        .filter(|request| request.url.path() == account("inbox_members"))
        .map(|request| {
            let body: Value = serde_json::from_slice(&request.body).unwrap();
            body["inbox_id"].as_u64().unwrap()
        })
        .collect()
}

#[tokio::test]
async fn a_chatwoot_that_answers_again_is_used_and_its_error_leaves_the_note() {
    let chatwoot = MockServer::start().await;
    Mock::given(method("GET"))
        .and(path(account("inboxes")))
        .respond_with(ResponseTemplate::new(403))
        .up_to_n_times(1)
        .mount(&chatwoot)
        .await;
    Mock::given(method("GET"))
        .and(path(account("inboxes")))
        .respond_with(json_reply(200, CHATWOOT_INBOXES))
        .mount(&chatwoot)
        .await;
    mount_inbox_members(&chatwoot).await;
    let members = members(&chatwoot);
    let inboxes = desk_inboxes(
        &chatwoot,
        &members,
        "Website\twebsite\tstaff\thttps://www.example.com\n",
    );

    inboxes.refresh().await;
    let down = inboxes.note().get();
    members.join_inboxes(4).await.unwrap();
    let joined_while_down = inboxes_joined(&chatwoot).await;

    inboxes.refresh().await;
    let up = inboxes.note().get();
    chatwoot.reset().await;
    mount_inbox_members(&chatwoot).await;
    members.join_inboxes(4).await.unwrap();

    assert!(
        down.as_deref()
            .is_some_and(|note| note.contains("could not list the Chatwoot inboxes")),
        "{down:?}"
    );
    assert_eq!(joined_while_down, [WEBSITE_INBOX, PHONE_INBOX]);
    assert_eq!(up, None);
    assert_eq!(inboxes_joined(&chatwoot).await, [WEBSITE_INBOX]);
}
