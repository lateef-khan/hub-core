// figment's Jail closure must return figment::Error, which is large.
#![allow(clippy::result_large_err)]

use figment::Jail;
use hub_settings::SettingsError;

use super::HubSettings;

#[test]
fn nothing_set_leaves_the_ports_and_the_drain_at_their_defaults() {
    Jail::expect_with(|_| {
        let settings = HubSettings::load().unwrap();

        assert_eq!(settings.public_port, 8800);
        assert_eq!(settings.private_port, 8801);
        assert_eq!(settings.drain().as_secs(), 50);
        Ok(())
    });
}

#[test]
fn without_the_address_or_the_key_open_webui_names_the_variable() {
    Jail::expect_with(|jail| {
        jail.set_env("OPENWEBUI_HUB_TOKEN", "sk-abc");
        let error = HubSettings::load().unwrap().open_webui().unwrap_err();
        assert_eq!(
            error,
            SettingsError::Missing {
                name: "OPENWEBUI_HUB_URL".into()
            }
        );

        jail.set_env("OPENWEBUI_HUB_TOKEN", "");
        jail.set_env("OPENWEBUI_HUB_URL", "http://open-webui:8080");
        let error = HubSettings::load().unwrap().open_webui().unwrap_err();
        assert_eq!(
            error,
            SettingsError::Missing {
                name: "OPENWEBUI_HUB_TOKEN".into()
            }
        );
        Ok(())
    });
}

#[test]
fn a_malformed_address_loads_and_open_webui_names_the_variable() {
    Jail::expect_with(|jail| {
        jail.set_env("OPENWEBUI_HUB_TOKEN", "sk-abc");
        jail.set_env("OPENWEBUI_HUB_URL", "http//open-webui:8080");
        let settings = HubSettings::load().unwrap();
        let error = settings.open_webui().unwrap_err();
        assert_eq!(
            error,
            SettingsError::Invalid {
                name: "OPENWEBUI_HUB_URL".into(),
                reason: "relative URL without a base".into(),
            }
        );
        Ok(())
    });
}

// An API key joins no room on Open WebUI's socket, so the answers need the account's password.
#[test]
fn without_the_password_open_webui_names_the_variable() {
    Jail::expect_with(|jail| {
        jail.set_env("OPENWEBUI_HUB_URL", "http://open-webui:8080");
        jail.set_env("OPENWEBUI_HUB_TOKEN", "sk-abc");
        let error = HubSettings::load().unwrap().open_webui().unwrap_err();
        assert_eq!(
            error,
            SettingsError::Missing {
                name: "OPENWEBUI_HUB_PASSWORD".into()
            }
        );

        jail.set_env("OPENWEBUI_HUB_PASSWORD", "  ");
        assert!(HubSettings::load().unwrap().open_webui().is_err());

        jail.set_env("OPENWEBUI_HUB_PASSWORD", "a-password");
        assert!(HubSettings::load().unwrap().open_webui().is_ok());
        Ok(())
    });
}
