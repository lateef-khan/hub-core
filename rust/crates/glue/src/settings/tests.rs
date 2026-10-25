// figment's Jail closure must return figment::Error, which is large.
#![allow(clippy::result_large_err)]

use figment::Jail;
use hub_settings::SettingsError;

use super::Settings;

fn set_required(jail: &mut Jail) {
    jail.set_env("OPENWEBUI_GLUE_URL", "http://open-webui:8080");
    jail.set_env("OPENWEBUI_GLUE_TOKEN", "sk-abc");
    jail.set_env("OPENWEBUI_GLUE_MODEL", "guest");
    jail.set_env("OPENWEBUI_GLUE_WEBSITE_INBOX", "5");
}

#[test]
fn only_the_required_settings_leave_the_rest_at_their_defaults() {
    Jail::expect_with(|jail| {
        set_required(jail);

        let settings = Settings::load().unwrap();

        assert_eq!(settings.model, "guest");
        assert_eq!(settings.website_inbox, 5);
        assert_eq!(settings.hours_inbox, None);
        assert_eq!(settings.chat_idle_minutes, 60);
        assert_eq!(settings.port, 8787);
        Ok(())
    });
}

#[test]
fn a_blank_hours_inbox_means_not_set_and_a_number_is_kept() {
    Jail::expect_with(|jail| {
        set_required(jail);
        jail.set_env("OPENWEBUI_GLUE_HOURS_INBOX", "");
        assert_eq!(Settings::load().unwrap().hours_inbox, None);

        jail.set_env("OPENWEBUI_GLUE_HOURS_INBOX", "3");
        assert_eq!(Settings::load().unwrap().hours_inbox, Some(3));
        Ok(())
    });
}

#[test]
fn a_missing_model_stops_the_program_and_names_the_variable() {
    Jail::expect_with(|jail| {
        jail.set_env("OPENWEBUI_GLUE_URL", "http://open-webui:8080");
        jail.set_env("OPENWEBUI_GLUE_TOKEN", "sk-abc");
        jail.set_env("OPENWEBUI_GLUE_WEBSITE_INBOX", "5");

        let error = Settings::load().unwrap_err();

        assert_eq!(
            error,
            SettingsError::Missing {
                name: "OPENWEBUI_GLUE_MODEL".into()
            }
        );
        Ok(())
    });
}

#[test]
fn a_missing_website_inbox_stops_the_program_and_names_the_variable() {
    Jail::expect_with(|jail| {
        jail.set_env("OPENWEBUI_GLUE_URL", "http://open-webui:8080");
        jail.set_env("OPENWEBUI_GLUE_TOKEN", "sk-abc");
        jail.set_env("OPENWEBUI_GLUE_MODEL", "guest");

        let error = Settings::load().unwrap_err();

        assert_eq!(
            error,
            SettingsError::Missing {
                name: "OPENWEBUI_GLUE_WEBSITE_INBOX".into()
            }
        );
        Ok(())
    });
}
