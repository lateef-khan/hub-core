//! The program's settings, read from the environment.
//!
//! `OPENWEBUI_DESK_*` belong to this feature. `CHATWOOT_URL`, `CHATWOOT_ACCOUNT_ID`,
//! `CHATWOOT_ADMIN_TOKEN` and `CHATWOOT_PLATFORM_TOKEN` are shared names.

mod blank_as_none;
mod chatwoot_settings;
mod roles;

use hub_settings::SettingsError;
use secrecy::SecretString;
use serde::Deserialize;
use url::Url;

pub use chatwoot_settings::ChatwootSettings;
pub use roles::Roles;

#[derive(Debug, Clone, Deserialize)]
pub struct Settings {
    /// ERPNext's address.
    pub erp_url: Url,
    /// The address a browser reaches ERPNext at, when it differs from `erp_url` (which may be an
    /// address only the containers can reach). Only the sign-in page it is sent to uses it.
    #[serde(default, deserialize_with = "blank_as_none::blank_as_none")]
    pub erp_public_url: Option<Url>,
    /// The id of the ERPNext OAuth client staff sign in with.
    pub client_id: String,
    pub client_secret: SecretString,
    /// The ERPNext roles that give access to Chatwoot; a user with any one of them may come in.
    /// Set as `OPENWEBUI_DESK_ROLE`, a comma-separated list.
    #[serde(rename = "role")]
    pub roles: Roles,
    /// Where staff reach this program from outside; ERPNext sends them back to
    /// `<public url>/desk/callback`.
    pub public_url: Url,
    /// The key and secret of the ERPNext API user the sweep reads users with.
    pub erp_api_key: String,
    pub erp_api_secret: SecretString,
    /// The inboxes new staff are put in; one left unset is skipped.
    #[serde(default, deserialize_with = "blank_as_none::blank_as_none")]
    pub phone_inbox: Option<u64>,
    #[serde(default, deserialize_with = "blank_as_none::blank_as_none")]
    pub website_inbox: Option<u64>,
    /// Minutes between two sweeps. The first runs at start.
    #[serde(default = "default_sweep_every")]
    pub sweep_every: u64,
}

fn default_sweep_every() -> u64 {
    5
}

impl Settings {
    /// A role list of only commas and spaces counts as not set, like a blank value.
    pub fn load() -> Result<Self, SettingsError> {
        let settings: Self = hub_settings::load("OPENWEBUI_DESK_")?;

        if settings.roles.is_empty() {
            return Err(SettingsError::Missing {
                name: "OPENWEBUI_DESK_ROLE".into(),
            });
        }

        Ok(settings)
    }

    /// The inboxes to put new staff in, in a fixed order, those that are set.
    pub fn inbox_ids(&self) -> Vec<u64> {
        [self.phone_inbox, self.website_inbox]
            .into_iter()
            .flatten()
            .collect()
    }
}

#[cfg(test)]
mod tests;
