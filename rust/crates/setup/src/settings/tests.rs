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
