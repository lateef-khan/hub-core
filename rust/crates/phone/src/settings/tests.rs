// figment's Jail closure must return figment::Error, which is large.
#![allow(clippy::result_large_err)]

use figment::Jail;
use hub_settings::SettingsError;

use super::Settings;
use crate::voice_provider::VoiceProviderKind;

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

        assert_eq!(settings.model, "phone");
        assert_eq!(settings.answer_wait_seconds, 120);
        Ok(())
    });
}

#[test]
fn the_voice_provider_is_openai_by_default_and_when_named() {
    Jail::expect_with(|jail| {
        set_required(jail);
        assert_eq!(
            Settings::load().unwrap().voice_provider,
            VoiceProviderKind::Openai
        );

        jail.set_env("OPENWEBUI_PHONE_VOICE_PROVIDER", "openai");
        assert_eq!(
            Settings::load().unwrap().voice_provider,
            VoiceProviderKind::Openai
        );
        Ok(())
    });
}

#[test]
fn a_voice_provider_that_is_not_built_stops_the_program_and_names_the_variable() {
    Jail::expect_with(|jail| {
        set_required(jail);
        jail.set_env("OPENWEBUI_PHONE_VOICE_PROVIDER", "elevenlabs");

        let error = Settings::load().unwrap_err();

        assert!(matches!(
            error,
            SettingsError::Invalid { ref name, ref reason }
                if name == "OPENWEBUI_PHONE_VOICE_PROVIDER" && reason.contains("openai")
        ));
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
