//! The feature's settings, read from the environment.
//!
//! `OPENWEBUI_GOTO_CALL_STATS_*` belong to this feature. `GOTO_CLIENT_ID`, `GOTO_CLIENT_SECRET`,
//! `GOTO_PERSONAL_ACCESS_TOKEN` and `GOTO_ACCOUNT_KEY` are the shared GoTo names, the same key as
//! the call log's.

use chrono_tz::Tz;
use hub_settings::SettingsError;
use secrecy::SecretString;
use serde::Deserialize;

#[derive(Debug, Clone, Deserialize)]
pub struct Settings {
    /// When set, a caller must send it as a bearer token. A Claude custom connector cannot, so it
    /// is for another client; Cloudflare Access is what keeps people out.
    #[serde(default)]
    pub token: Option<SecretString>,
    /// The public host names the server answers to, separated by commas, such as
    /// `call-stats.example.com`: only the host behind Cloudflare Access. The tunnel passes the
    /// name the caller used, so a call on any other host is refused.
    pub allowed_hosts: String,
    /// The zone of the days and hours, an IANA name such as `America/Chicago`. UTC when not set.
    #[serde(default)]
    pub time_zone: Option<Tz>,
    /// The feature's own database, for the queue cache. Without it `queue_stats` reads every
    /// call's report from GoTo.
    #[serde(default)]
    pub database_url: Option<SecretString>,
}

impl Settings {
    pub fn load() -> Result<Self, SettingsError> {
        let settings: Self = hub_settings::load("OPENWEBUI_GOTO_CALL_STATS_")?;
        if settings.allowed_hosts().is_empty() {
            return Err(SettingsError::Missing {
                name: "OPENWEBUI_GOTO_CALL_STATS_ALLOWED_HOSTS".into(),
            });
        }
        Ok(settings)
    }

    pub fn allowed_hosts(&self) -> Vec<String> {
        hub_mcp::host_names(Some(&self.allowed_hosts))
    }

    pub fn zone(&self) -> Tz {
        self.time_zone.unwrap_or(chrono_tz::UTC)
    }
}

#[cfg(test)]
mod tests;
