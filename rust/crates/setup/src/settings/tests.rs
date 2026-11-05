// figment's Jail closure must return figment::Error, which is large.
#![allow(clippy::result_large_err)]

use figment::Jail;
use hub_settings::SettingsError;

use super::Settings;

fn set_required(jail: &mut Jail) {
    jail.set_env("OPENWEBUI_SETUP_URL", "http://open-webui:8080");
    jail.set_env("OPENWEBUI_SETUP_TOKEN", "sk-abc");
    jail.set_env("OPENWEBUI_SETUP_AGENTS", "/company/agents.yaml");
    jail.set_env("OPENWEBUI_SETUP_HUB_DIR", "/hub/open-webui");
}

#[test]
fn a_blank_company_tools_folder_means_there_are_none() {
    Jail::expect_with(|jail| {
        set_required(jail);
        assert_eq!(Settings::load().unwrap().company_tools(), None);

        jail.set_env("OPENWEBUI_SETUP_COMPANY_TOOLS", "");
        assert_eq!(Settings::load().unwrap().company_tools(), None);

        jail.set_env("OPENWEBUI_SETUP_COMPANY_TOOLS", "/company/tools");
        assert_eq!(
            Settings::load().unwrap().company_tools().unwrap().to_str(),
            Some("/company/tools")
        );
        Ok(())
    });
}

#[test]
fn a_blank_company_filters_folder_means_there_are_none() {
    Jail::expect_with(|jail| {
        set_required(jail);
        jail.set_env("OPENWEBUI_SETUP_COMPANY_FILTERS", "");
        assert_eq!(Settings::load().unwrap().company_filters(), None);

        jail.set_env("OPENWEBUI_SETUP_COMPANY_FILTERS", "/company/filters");
        assert_eq!(
            Settings::load()
                .unwrap()
                .company_filters()
                .unwrap()
                .to_str(),
            Some("/company/filters")
        );
        Ok(())
    });
}

#[test]
fn a_missing_required_setting_is_named() {
    Jail::expect_with(|jail| {
        jail.set_env("OPENWEBUI_SETUP_URL", "http://open-webui:8080");
        jail.set_env("OPENWEBUI_SETUP_AGENTS", "/company/agents.yaml");
        jail.set_env("OPENWEBUI_SETUP_HUB_DIR", "/hub/open-webui");

        assert_eq!(
            Settings::load().unwrap_err(),
            SettingsError::Missing {
                name: "OPENWEBUI_SETUP_TOKEN".into()
            }
        );
        Ok(())
    });
}

#[test]
fn the_terminal_is_set_up_only_when_its_key_is_set() {
    Jail::expect_with(|jail| {
        set_required(jail);
        assert!(Settings::load().unwrap().terminal().is_none());

        jail.set_env("OPENWEBUI_SETUP_TERMINAL_KEY", "");
        assert!(Settings::load().unwrap().terminal().is_none());

        jail.set_env("OPENWEBUI_SETUP_TERMINAL_KEY", "terminal-key");
        let terminal = Settings::load().unwrap().terminal().unwrap();
        assert_eq!(terminal.url, "http://open-terminal:8000");

        jail.set_env(
            "OPENWEBUI_SETUP_TERMINAL_URL",
            "http://terminal.internal:9000",
        );
        let terminal = Settings::load().unwrap().terminal().unwrap();
        assert_eq!(terminal.url, "http://terminal.internal:9000");
        Ok(())
    });
}
