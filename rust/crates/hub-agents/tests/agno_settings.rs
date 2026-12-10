#![allow(clippy::result_large_err)]
//! The Agno client the chats and the phone share: its address and the program's own key.

use figment::Jail;
use hub_agents::settings::HubSettings;
use hub_settings::SettingsError;

/// RFC 8032 section 7.1, test 1: the secret key in PKCS#8 PEM, on one line as a secrets file
/// holds it.
const KEY_ONE_LINE: &str = "-----BEGIN PRIVATE KEY-----\\nMC4CAQAwBQYDK2VwBCIEIJ1hsZ3v/VpguoRK9JLsLMREScVpezJpGXA7rAMcrn9g\\n-----END PRIVATE KEY-----";

#[test]
fn agno_needs_its_address_and_the_programs_own_key_and_names_each() {
    Jail::expect_with(|jail| {
        let error = HubSettings::load().unwrap().agno().unwrap_err();
        assert_eq!(
            error,
            SettingsError::Missing {
                name: "OPENWEBUI_HUB_AGNO_URL".into()
            }
        );

        jail.set_env("OPENWEBUI_HUB_AGNO_URL", "http://agno:7777");
        let error = HubSettings::load().unwrap().agno().unwrap_err();
        assert_eq!(
            error,
            SettingsError::Missing {
                name: "OPENWEBUI_HUB_AGNO_KEY".into()
            }
        );

        jail.set_env("OPENWEBUI_HUB_AGNO_KEY", "not a key");
        let error = HubSettings::load().unwrap().agno().unwrap_err();
        assert!(
            matches!(&error, SettingsError::Invalid { name, .. } if name == "OPENWEBUI_HUB_AGNO_KEY"),
            "{error}"
        );

        jail.set_env("OPENWEBUI_HUB_AGNO_KEY", KEY_ONE_LINE);
        assert!(HubSettings::load().unwrap().agno().is_ok());
        Ok(())
    });
}
