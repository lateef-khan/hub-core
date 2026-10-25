mod support;

use serde_json::json;
use support::*;
use wiremock::matchers::{method, path};
use wiremock::{Mock, MockServer};

// The replies are shaped after Chatwoot 4.18's views (`users/token`, `profile`,
// `notification_settings`): user 4 starts with Chatwoot's default, push for an assignment only,
// and has a dashboard setting of their own, which must stay. The user's own calls carry the
// token the Platform App gave.

#[tokio::test]
async fn a_new_user_gets_push_for_a_new_conversation_a_mention_and_an_assignment_and_a_sound_for_the_unassigned_and_keeps_their_own_settings()
 {
    let server = MockServer::start().await;
    mount_alerts_for_a_new_user(&server, 4).await;

    assert!(alerts(&server).turn_on(4).await.unwrap());

    assert_eq!(
        calls(&server).await,
        vec![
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
        ]
    );
    // The email flags and the push flag the user had are sent back with the new ones.
    assert_eq!(
        bodies(&server, "PATCH", &account("notification_settings")).await,
        vec![json!({"notification_settings": {
            "selected_email_flags": ["email_conversation_assignment"],
            "selected_push_flags": ["push_conversation_assignment", "push_conversation_creation", "push_conversation_mention"]
        }})]
    );
    // The setting Chatwoot replaces whole is sent back with the user's own keys.
    assert_eq!(
        bodies(&server, "PUT", "/api/v1/profile").await,
        vec![json!({"profile": {"ui_settings": {
            "is_contact_sidebar_open": false,
            "notification_tone": "ding",
            "enable_audio_alerts": "unassigned",
            "hub_alerts_applied": true
        }}})]
    );
}

// A user who turned it all off after the program turned it on has decided; it does not turn it on
// again.
#[tokio::test]
async fn a_user_the_program_did_this_for_before_is_left_alone() {
    let server = MockServer::start().await;
    Mock::given(method("POST"))
        .and(path(platform("users/4/token")))
        .respond_with(json_reply(200, fixture("user_token")))
        .mount(&server)
        .await;
    Mock::given(method("GET"))
        .and(path("/api/v1/profile"))
        .respond_with(json_reply(200, fixture("profile_alerts_applied")))
        .mount(&server)
        .await;

    assert!(!alerts(&server).turn_on(4).await.unwrap());

    let methods: Vec<_> = calls(&server)
        .await
        .into_iter()
        .map(|call| call.0)
        .collect();
    assert_eq!(methods, ["POST", "GET"]);
}

#[tokio::test]
async fn what_is_already_on_is_not_sent_again_and_a_sound_for_every_conversation_stays() {
    let server = MockServer::start().await;
    Mock::given(method("POST"))
        .and(path(platform("users/4/token")))
        .respond_with(json_reply(200, fixture("user_token")))
        .mount(&server)
        .await;
    Mock::given(method("GET"))
        .and(path("/api/v1/profile"))
        .respond_with(json_reply(200, fixture("profile_alerts_all_on")))
        .mount(&server)
        .await;
    Mock::given(method("PUT"))
        .and(path("/api/v1/profile"))
        .respond_with(json_reply(200, fixture("profile_alerts_all_on")))
        .mount(&server)
        .await;
    Mock::given(method("GET"))
        .and(path(account("notification_settings")))
        .respond_with(json_reply(200, fixture("notification_settings_all_on")))
        .mount(&server)
        .await;

    assert!(alerts(&server).turn_on(4).await.unwrap());

    let methods: Vec<_> = calls(&server)
        .await
        .into_iter()
        .map(|call| call.0)
        .collect();
    assert_eq!(methods, ["POST", "GET", "GET", "PUT"]);
    assert_eq!(
        bodies(&server, "PUT", "/api/v1/profile").await,
        vec![json!({"profile": {"ui_settings": {
            "enable_audio_alerts": "all",
            "always_play_audio_alert": true,
            "hub_alerts_applied": true
        }}})]
    );
}

// The Platform App can ask for the token only of a user it made; a refusal must not stop a
// sign-in.
#[tokio::test]
async fn a_user_the_platform_app_did_not_make_is_skipped_without_an_error() {
    for status in [401, 404] {
        let server = MockServer::start().await;
        Mock::given(method("POST"))
            .and(path(platform("users/4/token")))
            .respond_with(json_reply(status, "{}"))
            .mount(&server)
            .await;

        alerts(&server).try_turn_on(4).await;

        assert_eq!(calls(&server).await.len(), 1, "after a {status}");
    }
}
