// figment's Jail closure must return figment::Error, which is large.
#![allow(clippy::result_large_err)]

use chrono_tz::America::Chicago;
use figment::Jail;
use hub_settings::SettingsError;

use super::Settings;

#[test]
fn the_feature_is_off_without_a_token_and_the_variable_is_named() {
    Jail::expect_with(|jail| {
        jail.set_env(
            "OPENWEBUI_GOTO_CALL_STATS_ALLOWED_HOSTS",
            "calls.example.test",
        );

        let error = Settings::load().unwrap_err();

        assert!(matches!(
            error,
            SettingsError::Missing { ref name } if name == "OPENWEBUI_GOTO_CALL_STATS_TOKEN"
        ));
        Ok(())
    });
}

#[test]
fn the_feature_is_off_without_a_host_name() {
    Jail::expect_with(|jail| {
        jail.set_env("OPENWEBUI_GOTO_CALL_STATS_TOKEN", "probe");
        jail.set_env("OPENWEBUI_GOTO_CALL_STATS_ALLOWED_HOSTS", " , ");

        let error = Settings::load().unwrap_err();

        assert!(matches!(
            error,
            SettingsError::Missing { ref name } if name == "OPENWEBUI_GOTO_CALL_STATS_ALLOWED_HOSTS"
        ));
        Ok(())
    });
}

#[test]
fn the_zone_is_utc_until_set_and_the_host_names_are_split_at_commas() {
    Jail::expect_with(|jail| {
        jail.set_env("OPENWEBUI_GOTO_CALL_STATS_TOKEN", "probe");
        jail.set_env(
            "OPENWEBUI_GOTO_CALL_STATS_ALLOWED_HOSTS",
            "calls.example.test, localhost",
        );
        let settings = Settings::load().unwrap();
        assert_eq!(settings.zone(), chrono_tz::UTC);
        assert_eq!(
            settings.allowed_hosts(),
            ["calls.example.test", "localhost"]
        );

        jail.set_env("OPENWEBUI_GOTO_CALL_STATS_TIME_ZONE", "America/Chicago");
        assert_eq!(Settings::load().unwrap().zone(), Chicago);
        Ok(())
    });
}
