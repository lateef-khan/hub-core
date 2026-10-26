// figment's Jail closure must return figment::Error, which is large.
#![allow(clippy::result_large_err)]

use std::time::Duration;

use figment::Jail;
use glue::GlueFeature;
use hub_host::{ChatRule, HostContext};
use open_webui::OpenWebUiClient;
use url::Url;

fn start(vars: &[(&str, &str)]) -> Result<hub_host::Mount, hub_host::StartError> {
    let mut mount = None;
    Jail::expect_with(|jail| {
        for (name, value) in vars {
            jail.set_env(name, value);
        }
        let client = OpenWebUiClient::new(
            Url::parse("http://open-webui.invalid").unwrap(),
            "sk-hub".to_owned().into(),
        );
        mount = Some(
            tokio::runtime::Builder::new_current_thread()
                .build()
                .unwrap()
                .block_on(GlueFeature::start(&HostContext::default(), &client)),
        );
        Ok(())
    });
    mount.unwrap()
}

const REQUIRED: [(&str, &str); 7] = [
    ("OPENWEBUI_GLUE_MODEL", "guest"),
    ("OPENWEBUI_GLUE_WEBSITE_INBOX", "5"),
    ("CHATWOOT_URL", "http://chatwoot.invalid"),
    ("CHATWOOT_ACCOUNT_ID", "1"),
    ("CHATWOOT_ADMIN_TOKEN", "admin"),
    ("CHATWOOT_BOT_TOKEN", "bot"),
    ("OPENWEBUI_GLUE_CHAT_IDLE_MINUTES", "45"),
];

#[test]
fn the_web_chats_are_swept_when_idle_for_the_minutes_the_setting_says() {
    let mount = start(&REQUIRED).unwrap();

    assert_eq!(
        mount.chat_rules,
        [ChatRule {
            prefix: "chatwoot:",
            idle: Duration::from_secs(45 * 60),
        }]
    );
}

#[test]
fn glue_answers_on_the_private_port_only() {
    let mount = start(&REQUIRED).unwrap();

    assert!(mount.private.is_some());
    assert!(mount.public.is_none());
}
