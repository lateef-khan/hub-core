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

        assert!(settings.roles.allows(&["Desk Staff".to_owned()]));
        assert_eq!(settings.sweep_every, 5);
        assert!(settings.inbox_ids().is_empty());
        Ok(())
    });
}

#[test]
fn a_blank_inbox_is_skipped_and_the_others_keep_their_order() {
    Jail::expect_with(|jail| {
        set_required(jail);
        jail.set_env("OPENWEBUI_DESK_PHONE_INBOX", "");
        jail.set_env("OPENWEBUI_DESK_WEBSITE_INBOX", "5");

        assert_eq!(Settings::load().unwrap().inbox_ids(), vec![5]);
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

fn held(names: &[&str]) -> Vec<String> {
    names.iter().map(|name| (*name).to_owned()).collect()
}

fn roles_from(value: &str) -> Settings {
    let mut settings = None;
    Jail::expect_with(|jail| {
        set_required(jail);
        jail.set_env("OPENWEBUI_DESK_ROLE", value);
        settings = Some(Settings::load().unwrap());
        Ok(())
    });
    settings.unwrap()
}

#[test]
fn one_role_name_lets_in_only_a_user_who_holds_it() {
    let roles = roles_from("Desk Staff").roles;

    assert!(roles.allows(&held(&["Sales User", "Desk Staff"])));
    assert!(!roles.allows(&held(&["Sales User"])));
}

#[test]
fn a_user_with_any_listed_role_is_let_in() {
    let roles = roles_from("Desk Admin,Desk Manager,Desk Staff").roles;

    assert!(roles.allows(&held(&["Desk Manager"])));
    assert!(roles.allows(&held(&["Sales User", "Desk Staff"])));
    assert!(!roles.allows(&held(&["Sales User", "Desk"])));
}

#[test]
fn spaces_around_names_and_empty_items_are_ignored() {
    let roles = roles_from("  Desk Admin ,, Desk Staff ,").roles;

    assert!(roles.allows(&held(&["Desk Admin"])));
    assert!(roles.allows(&held(&["Desk Staff"])));
    assert!(!roles.allows(&held(&[""])));
}

#[test]
fn a_list_of_only_separators_counts_as_not_set() {
    for value in [",", " , ,"] {
        Jail::expect_with(|jail| {
            set_required(jail);
            jail.set_env("OPENWEBUI_DESK_ROLE", value);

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
}

#[test]
fn a_blank_role_counts_as_not_set() {
    Jail::expect_with(|jail| {
        set_required(jail);
        jail.set_env("OPENWEBUI_DESK_ROLE", "");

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
