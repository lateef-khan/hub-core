// figment's Jail closure must return figment::Error, which is large.
#![allow(clippy::result_large_err)]

use figment::Jail;

use super::Settings;

#[test]
fn with_nothing_set_the_waits_are_their_defaults() {
    Jail::expect_with(|_| {
        let settings = Settings::load().unwrap();

        assert_eq!(settings.chat_idle_minutes, 60);
        assert_eq!(settings.answer_wait_seconds, 120);
        Ok(())
    });
}

#[test]
fn the_waits_are_read_under_the_chat_prefix() {
    Jail::expect_with(|jail| {
        jail.set_env("OPENWEBUI_CHAT_CHAT_IDLE_MINUTES", "45");
        jail.set_env("OPENWEBUI_CHAT_ANSWER_WAIT_SECONDS", "30");

        let settings = Settings::load().unwrap();

        assert_eq!(settings.chat_idle_minutes, 45);
        assert_eq!(settings.answer_wait_seconds, 30);
        Ok(())
    });
}
