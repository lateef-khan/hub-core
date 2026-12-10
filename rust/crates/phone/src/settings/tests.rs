#![allow(clippy::result_large_err)]

use figment::Jail;
use hub_settings::{Answerer, SettingsError};

use super::Settings;

fn set_required(jail: &mut Jail) {
    set_all_but_the_secret(jail);
    jail.set_env("OPENWEBUI_PHONE_WEBHOOK_SECRET", "whsec_abc");
}

fn set_all_but_the_secret(jail: &mut Jail) {
    jail.set_env("OPENWEBUI_PHONE_MODEL", "phone");
    jail.set_env("OPENWEBUI_PHONE_FILE", "/voice/phone.yaml");
    jail.set_env(
        "OPENWEBUI_PHONE_INSTRUCTIONS_FILE",
        "/voice/instructions.md",
    );
    jail.set_env("OPENWEBUI_PHONE_GREETING_FILE", "/voice/greeting.txt");
    jail.set_env("OPENWEBUI_PHONE_FALLBACK_NUMBER", "+12015550100");
}

#[test]
fn only_the_required_settings_leave_the_rest_at_their_defaults() {
    Jail::expect_with(|jail| {
        set_required(jail);

        let settings = Settings::load().unwrap();

        assert_eq!(
            settings.model,
            Answerer::OpenWebUi {
                model: "phone".to_owned()
            }
        );
        assert_eq!(settings.answer_wait_seconds, 120);
        Ok(())
    });
}

#[test]
fn a_missing_webhook_secret_stops_the_program_and_names_the_variable() {
    Jail::expect_with(|jail| {
        set_all_but_the_secret(jail);

        let error = Settings::load().unwrap_err();

        assert_eq!(
            error,
            SettingsError::Missing {
                name: "OPENWEBUI_PHONE_WEBHOOK_SECRET".into()
            }
        );
        Ok(())
    });
}

#[test]
fn the_fallback_number_keeps_its_plus_however_the_environment_reads_it() {
    Jail::expect_with(|jail| {
        set_required(jail);
        assert_eq!(Settings::load().unwrap().fallback_number, "+12015550100");

        jail.set_env("OPENWEBUI_PHONE_FALLBACK_NUMBER", "\"+1 (201) 555-0100\"");
        assert_eq!(Settings::load().unwrap().fallback_number, "+12015550100");
        Ok(())
    });
}

#[test]
fn a_fallback_number_that_is_not_a_number_stops_the_program_and_names_the_variable() {
    Jail::expect_with(|jail| {
        set_required(jail);
        jail.set_env("OPENWEBUI_PHONE_FALLBACK_NUMBER", "1101");

        let error = Settings::load().unwrap_err();

        assert!(matches!(
            error,
            SettingsError::Invalid { ref name, .. } if name == "OPENWEBUI_PHONE_FALLBACK_NUMBER"
        ));
        Ok(())
    });
}

#[test]
fn no_fallback_models_means_none() {
    Jail::expect_with(|jail| {
        set_required(jail);
        assert!(Settings::load().unwrap().fallback_models.is_empty());

        jail.set_env("OPENWEBUI_PHONE_FALLBACK_MODELS", "  ");
        assert!(Settings::load().unwrap().fallback_models.is_empty());
        Ok(())
    });
}

#[test]
fn fallback_models_are_a_comma_list_read_in_order() {
    Jail::expect_with(|jail| {
        set_required(jail);
        jail.set_env(
            "OPENWEBUI_PHONE_FALLBACK_MODELS",
            "muse-spark-1.3-contributor, glm-5.3 ,,kimi-k3",
        );

        assert_eq!(
            Settings::load().unwrap().fallback_models,
            ["muse-spark-1.3-contributor", "glm-5.3", "kimi-k3"]
        );
        Ok(())
    });
}

#[test]
fn the_phone_line_is_answered_by_an_agno_agent_only_when_the_model_says_agno() {
    Jail::expect_with(|jail| {
        set_required(jail);
        jail.set_env("OPENWEBUI_PHONE_MODEL", "agno:phone-helper");

        assert_eq!(
            Settings::load().unwrap().model,
            Answerer::Agno {
                agent: "phone-helper".to_owned()
            }
        );

        jail.set_env("OPENWEBUI_PHONE_MODEL", "agno:");
        let error = Settings::load().unwrap_err();
        assert!(
            matches!(&error, SettingsError::Invalid { name, .. } if name == "OPENWEBUI_PHONE_MODEL"),
            "{error}"
        );
        Ok(())
    });
}
