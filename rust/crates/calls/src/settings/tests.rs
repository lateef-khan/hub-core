// figment's Jail closure must return figment::Error, which is large.
#![allow(clippy::result_large_err)]

use secrecy::ExposeSecret;
use std::time::Duration;

use chrono_tz::America::Chicago;
use figment::Jail;
use hub_settings::SettingsError;

use super::{GoToSettings, Settings};

#[test]
fn only_the_required_setting_leaves_the_rest_at_their_defaults() {
    Jail::expect_with(|jail| {
        jail.set_env("OPENWEBUI_CALLS_PHONE_INBOX_ID", "1");

        let settings = Settings::load().unwrap();
        let options = settings.call_log_options();

        assert_eq!(settings.phone_inbox_id, 1);
        assert!(!settings.enabled);
        assert_eq!(options.catch_up_every, Duration::from_secs(600));
        assert_eq!(options.catch_up_window, Duration::from_secs(7200));
        assert_eq!(options.catch_up_from, None);
        assert_eq!(
            options.report_waits,
            [30, 60, 60].map(Duration::from_secs).to_vec()
        );
        assert_eq!(
            options.resolve_waits,
            [1, 5].map(Duration::from_secs).to_vec()
        );
        assert_eq!(options.time_zone, chrono_tz::UTC);
        Ok(())
    });
}

#[test]
fn a_missing_inbox_stops_the_program_and_names_the_variable() {
    Jail::expect_with(|_jail| {
        let error = Settings::load().unwrap_err();

        assert_eq!(
            error,
            SettingsError::Missing {
                name: "OPENWEBUI_CALLS_PHONE_INBOX_ID".into()
            }
        );
        Ok(())
    });
}

#[test]
fn times_waits_and_the_zone_are_read_with_their_units() {
    Jail::expect_with(|jail| {
        jail.set_env("OPENWEBUI_CALLS_PHONE_INBOX_ID", "1");
        jail.set_env("OPENWEBUI_CALLS_CATCH_UP_EVERY", "5m");
        jail.set_env("OPENWEBUI_CALLS_CATCH_UP_WINDOW", "90m");
        jail.set_env("OPENWEBUI_CALLS_CATCH_UP_FROM", "2026-09-01T00:00:00Z");
        jail.set_env("OPENWEBUI_CALLS_REPORT_WAITS", "2s, 3s");
        jail.set_env("OPENWEBUI_CALLS_RESOLVE_WAITS", "4s");
        jail.set_env("OPENWEBUI_CALLS_TIME_ZONE", "America/Chicago");

        let options = Settings::load().unwrap().call_log_options();

        assert_eq!(options.catch_up_every, Duration::from_secs(300));
        assert_eq!(options.catch_up_window, Duration::from_secs(5400));
        assert_eq!(
            options.catch_up_from,
            Some("2026-09-01T00:00:00Z".parse().unwrap())
        );
        assert_eq!(
            options.report_waits,
            [2, 3].map(Duration::from_secs).to_vec()
        );
        assert_eq!(options.resolve_waits, [4].map(Duration::from_secs).to_vec());
        assert_eq!(options.time_zone, Chicago);
        Ok(())
    });
}

#[test]
fn a_blank_value_means_not_set() {
    Jail::expect_with(|jail| {
        jail.set_env("OPENWEBUI_CALLS_PHONE_INBOX_ID", "1");
        jail.set_env("OPENWEBUI_CALLS_FALLBACK_TEAM_ID", "");
        jail.set_env("OPENWEBUI_CALLS_CATCH_UP_FROM", "");
        jail.set_env("OPENWEBUI_CALLS_TIME_ZONE", "");
        jail.set_env("OPENWEBUI_CALLS_REPORT_WAITS", "");

        let settings = Settings::load().unwrap();

        assert_eq!(settings.fallback_team_id, None);
        assert_eq!(settings.call_log_options().catch_up_from, None);
        assert_eq!(settings.call_log_options().time_zone, chrono_tz::UTC);
        assert_eq!(settings.call_log_options().report_waits.len(), 3);
        Ok(())
    });
}

#[test]
fn a_time_without_a_unit_is_refused_with_the_variable_named() {
    Jail::expect_with(|jail| {
        jail.set_env("OPENWEBUI_CALLS_PHONE_INBOX_ID", "1");
        jail.set_env("OPENWEBUI_CALLS_CATCH_UP_EVERY", "600");

        let error = Settings::load().unwrap_err();

        assert!(matches!(
            error,
            SettingsError::Invalid { ref name, .. } if name == "OPENWEBUI_CALLS_CATCH_UP_EVERY"
        ));
        Ok(())
    });
}

#[test]
fn the_channel_job_needs_the_public_address_the_secret_and_the_nickname() {
    Jail::expect_with(|jail| {
        jail.set_env("OPENWEBUI_CALLS_PHONE_INBOX_ID", "1");
        jail.set_env(
            "OPENWEBUI_CALLS_PUBLIC_URL",
            "https://hub.example.test/calls",
        );
        jail.set_env("OPENWEBUI_CALLS_WEBHOOK_SECRET", "probe");
        assert!(Settings::load().unwrap().channel().is_none());

        jail.set_env("OPENWEBUI_CALLS_CHANNEL_NICKNAME", "probe-channel");
        let settings = Settings::load().unwrap();
        let (url, nickname) = settings.channel().unwrap();

        assert_eq!(
            url.expose_secret(),
            "https://hub.example.test/calls/goto/webhook/probe"
        );
        assert_eq!(nickname, "probe-channel");
        Ok(())
    });
}

#[test]
fn a_public_address_without_calls_on_the_end_is_refused_with_the_variable_named() {
    Jail::expect_with(|jail| {
        jail.set_env("OPENWEBUI_CALLS_PHONE_INBOX_ID", "1");
        jail.set_env("OPENWEBUI_CALLS_PUBLIC_URL", "https://hub.example.test");

        let error = Settings::load().unwrap_err();

        assert_eq!(
            error.to_string(),
            "OPENWEBUI_CALLS_PUBLIC_URL is not valid: it must end in /calls, such as https://hub.example.test/calls"
        );
        Ok(())
    });
}

#[test]
fn an_account_key_of_digits_is_read_as_text() {
    Jail::expect_with(|jail| {
        jail.set_env("GOTO_CLIENT_ID", "client-id");
        jail.set_env("GOTO_CLIENT_SECRET", "client-secret");
        jail.set_env("GOTO_PERSONAL_ACCESS_TOKEN", "pat");
        jail.set_env("GOTO_ACCOUNT_KEY", "1234567890123456789");

        let settings = GoToSettings::load().unwrap();

        assert_eq!(settings.account_key, "1234567890123456789");
        assert_eq!(
            settings.credentials().account_key.as_deref(),
            Some("1234567890123456789")
        );
        Ok(())
    });
}
