// figment's Jail closure must return figment::Error, which is large.
#![allow(clippy::result_large_err)]

use figment::Jail;
use hub_settings::SettingsError;
use secrecy::ExposeSecret;

use super::Settings;

const REQUIRED: [(&str, &str); 7] = [
    ("OPENWEBUI_DESK_ERP_URL", "https://erp.example.test"),
    ("OPENWEBUI_DESK_CLIENT_ID", "desk"),
    ("OPENWEBUI_DESK_CLIENT_SECRET", "s3cret"),
    ("OPENWEBUI_DESK_ROLE", "Desk Staff"),
    ("OPENWEBUI_DESK_PUBLIC_URL", "https://desk.example.test"),
    ("OPENWEBUI_DESK_ERP_API_KEY", "key"),
    ("OPENWEBUI_DESK_ERP_API_SECRET", "secret"),
];

fn set_required(jail: &mut Jail) {
    for (name, value) in REQUIRED {
        jail.set_env(name, value);
    }
}

#[test]
fn only_the_required_settings_leave_the_rest_at_their_defaults() {
    Jail::expect_with(|jail| {
        set_required(jail);

        let settings = Settings::load().unwrap();

        assert_eq!(settings.role, "Desk Staff");
        assert_eq!(settings.sweep_every, 5);
        assert_eq!(settings.port, 8794);
        assert!(settings.inbox_ids().is_empty());
        Ok(())
    });
}

#[test]
fn a_blank_inbox_is_skipped_and_the_others_keep_their_order() {
    Jail::expect_with(|jail| {
        set_required(jail);
        jail.set_env("OPENWEBUI_DESK_CHAT_INBOX", "1");
        jail.set_env("OPENWEBUI_DESK_PHONE_INBOX", "");
        jail.set_env("OPENWEBUI_DESK_WEBSITE_INBOX", "5");

        assert_eq!(Settings::load().unwrap().inbox_ids(), vec![1, 5]);
        Ok(())
    });
}

#[test]
fn a_missing_role_stops_the_program_and_names_the_variable() {
    Jail::expect_with(|jail| {
        for (name, value) in REQUIRED {
            if name != "OPENWEBUI_DESK_ROLE" {
                jail.set_env(name, value);
            }
        }

        let error = Settings::load().unwrap_err();

        assert_eq!(
            error,
            SettingsError::Missing {
                name: "OPENWEBUI_DESK_ROLE".into()
            }
        );
        Ok(())
    });
}

#[test]
fn ids_and_secrets_of_digits_are_read_as_text() {
    Jail::expect_with(|jail| {
        set_required(jail);
        jail.set_env("OPENWEBUI_DESK_CLIENT_ID", "0123456789");
        jail.set_env("OPENWEBUI_DESK_CLIENT_SECRET", "9876543210");
        jail.set_env("OPENWEBUI_DESK_ERP_API_KEY", "1234567890");
        jail.set_env("OPENWEBUI_DESK_ERP_API_SECRET", "5555555555");

        let settings = Settings::load().unwrap();

        assert_eq!(settings.client_id, "0123456789");
        assert_eq!(settings.client_secret.expose_secret(), "9876543210");
        assert_eq!(settings.erp_api_key, "1234567890");
        assert_eq!(settings.erp_api_secret.expose_secret(), "5555555555");
        Ok(())
    });
}
