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
        assert!(settings.off().is_empty());
        Ok(())
    });
}

#[test]
fn the_off_list_is_split_on_commas_and_kept_in_lower_case() {
    Jail::expect_with(|jail| {
        jail.set_env("OPENWEBUI_HUB_OFF", "Calls, desk ,,");

        let settings = HubSettings::load().unwrap();

        assert_eq!(settings.off(), ["calls", "desk"]);
        assert!(settings.keeps_off("desk"));
        assert!(!settings.keeps_off("kb"));
        Ok(())
    });
}

#[test]
fn a_name_that_is_no_feature_is_found() {
    Jail::expect_with(|jail| {
        jail.set_env("OPENWEBUI_HUB_OFF", "calls,phone");

        assert_eq!(HubSettings::load().unwrap().unknown_off(), ["phone"]);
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
