#![allow(clippy::result_large_err)]

use std::time::Duration;

use agno::{AgnoClient, RunKey};
use chat::ChatFeature;
use figment::Jail;
use hub_host::{ChatRule, HostContext, Mount, StartError};
use hub_settings::SettingsError;
use open_webui::OpenWebUiClient;
use secrecy::SecretString;
use url::Url;
use wiremock::matchers::{method, path};
use wiremock::{Mock, MockServer, ResponseTemplate};

/// Chatwoot's inboxes: the site's and the phone's.
const CHATWOOT_INBOXES: &str = r#"{"payload": [
    {"id": 5, "name": "Website", "channel_type": "Channel::WebWidget"},
    {"id": 8, "name": "Phone", "channel_type": "Channel::Api"}
]}"#;

/// RFC 8032 section 7.1, test 1: the secret key in PKCS#8 PEM.
const KEY_PEM: &str = "-----BEGIN PRIVATE KEY-----\nMC4CAQAwBQYDK2VwBCIEIJ1hsZ3v/VpguoRK9JLsLMREScVpezJpGXA7rAMcrn9g\n-----END PRIVATE KEY-----\n";

fn no_agno() -> Result<AgnoClient, SettingsError> {
    Err(SettingsError::Missing {
        name: "OPENWEBUI_HUB_AGNO_URL".into(),
    })
}

fn agno() -> Result<AgnoClient, SettingsError> {
    let key = RunKey::from_pem(&SecretString::from(KEY_PEM)).unwrap();
    Ok(AgnoClient::new(
        Url::parse("http://agno.invalid").unwrap(),
        key,
    ))
}

/// Starts the feature with the inbox file `inboxes`, the settings `vars`, no Agno, and a Chatwoot
/// that has the inboxes above.
fn start(inboxes: &str, vars: &[(&str, &str)]) -> Result<Mount, StartError> {
    start_with(inboxes, vars, &no_agno())
}

fn start_with(
    inboxes: &str,
    vars: &[(&str, &str)],
    agno: &Result<AgnoClient, SettingsError>,
) -> Result<Mount, StartError> {
    let runtime = tokio::runtime::Builder::new_current_thread()
        .enable_all()
        .build()
        .unwrap();
    let chatwoot = runtime.block_on(async {
        let server = MockServer::start().await;
        Mock::given(method("GET"))
            .and(path("/api/v1/accounts/1/inboxes"))
            .respond_with(
                ResponseTemplate::new(200).set_body_raw(CHATWOOT_INBOXES, "application/json"),
            )
            .mount(&server)
            .await;
        server
    });

    let mut mount = None;
    Jail::expect_with(|jail| {
        jail.create_file("inboxes.tsv", inboxes)?;
        let file = jail.directory().join("inboxes.tsv");
        jail.set_env("OPENWEBUI_HUB_INBOX_FILE", file.display());
        jail.set_env("CHATWOOT_URL", chatwoot.uri());
        jail.set_env("CHATWOOT_ACCOUNT_ID", "1");
        jail.set_env("CHATWOOT_ADMIN_TOKEN", "admin");
        jail.set_env("CHATWOOT_BOT_TOKEN", "bot");
        for (name, value) in vars {
            jail.set_env(name, value);
        }
        let client = OpenWebUiClient::new(
            Url::parse("http://open-webui.invalid").unwrap(),
            "sk-hub".to_owned().into(),
        );
        mount = Some(runtime.block_on(ChatFeature::start(
            &HostContext::default(),
            &client,
            agno.clone(),
        )));
        Ok(())
    });
    mount.unwrap()
}

const ONE_CHAT: &str = "Website\twebsite\tchat guest\thttps://www.example.com\nPhone\tapi\tphone\n";

#[test]
fn the_chats_are_swept_when_idle_for_the_minutes_the_setting_says() {
    let mount = start(ONE_CHAT, &[("OPENWEBUI_CHAT_CHAT_IDLE_MINUTES", "45")]).unwrap();

    assert_eq!(
        mount.chat_rules,
        [ChatRule {
            prefix: "chatwoot:",
            idle: Duration::from_secs(45 * 60),
        }]
    );
}

#[test]
fn the_chats_are_answered_on_the_private_port_only() {
    let mount = start(ONE_CHAT, &[]).unwrap();

    assert!(mount.private.is_some());
    assert!(mount.public.is_none());
}

#[test]
fn an_inbox_file_with_no_chat_turns_the_feature_off() {
    let error = start("Phone\tapi\tphone\n", &[]).unwrap_err();

    assert!(
        matches!(&error, StartError::Off(reason) if reason.contains("inboxes.tsv")),
        "{error}"
    );
}

#[test]
fn a_chat_inbox_chatwoot_does_not_have_yet_is_named_in_health() {
    let mount = start(&format!("{ONE_CHAT}WhatsApp\texisting\tchat guest\n"), &[]).unwrap();

    let note = mount.note.get();
    assert!(
        note.as_deref()
            .is_some_and(|note| note.contains("'WhatsApp'")),
        "{note:?}"
    );
}

const AGNO_CHAT: &str =
    "Website\twebsite\tchat agno:helper\thttps://www.example.com\nPhone\tapi\tphone\n";

#[test]
fn an_inbox_answered_by_an_agno_agent_needs_agno_and_names_its_setting() {
    let error = start(AGNO_CHAT, &[]).unwrap_err();

    assert!(
        matches!(&error, StartError::Off(reason) if reason.contains("OPENWEBUI_HUB_AGNO_URL")),
        "{error}"
    );
    assert!(start_with(AGNO_CHAT, &[], &agno()).is_ok());
}

#[test]
fn agno_with_no_agent_names_the_inbox() {
    let error = start(
        "Website\twebsite\tchat agno:\thttps://www.example.com\n",
        &[],
    )
    .unwrap_err();

    assert!(
        matches!(&error, StartError::Off(reason) if reason.contains("Website") && reason.contains("agno:<agent>")),
        "{error}"
    );
}
