//! The program's settings, read from the environment.
//!
//! `OPENWEBUI_CALLS_*` belong to this feature. `CHATWOOT_URL`, `CHATWOOT_ACCOUNT_ID`,
//! `CHATWOOT_ADMIN_TOKEN` and `CHATWOOT_BOT_TOKEN`, and `GOTO_CLIENT_ID`, `GOTO_CLIENT_SECRET`,
//! `GOTO_PERSONAL_ACCESS_TOKEN` and `GOTO_ACCOUNT_KEY`, are shared names, and so is
//! `OPENWEBUI_HUB_INBOX_FILE`: the calls go to the inbox it says `phone` for.

mod chatwoot_settings;
mod goto_settings;
mod utils;

use secrecy::{ExposeSecret, SecretString};
use std::time::Duration;

use chrono::{DateTime, Utc};
use chrono_tz::Tz;
use hub_settings::SettingsError;
use serde::Deserialize;
use url::Url;

pub use chatwoot_settings::ChatwootSettings;
pub use goto_settings::GoToSettings;

use crate::call_log::CallLogOptions;
use crate::channel::webhook_url;
use utils::blank_as_none::{blank_as_none, blank_secret};
use utils::durations::{duration, durations};

#[derive(Debug, Clone, Deserialize)]
pub struct Settings {
    /// The team a ring note mentions when nobody's own line rings and the conversation has no
    /// team.
    #[serde(default, deserialize_with = "blank_as_none")]
    pub fallback_team_id: Option<u64>,
    /// Whether the call log copies ended calls into Chatwoot. Off by default, so a test setup
    /// never copies real calls. Only one program may run the call log.
    #[serde(default)]
    pub enabled: bool,
    /// The long random value in the webhook path. Without it every post is refused.
    #[serde(default, deserialize_with = "blank_secret")]
    pub webhook_secret: Option<SecretString>,
    /// The public https address of the routes, with `/calls` on the end, such as
    /// `https://hub.example.test/calls`.
    #[serde(default, deserialize_with = "blank_as_none")]
    pub public_url: Option<Url>,
    /// The name of this program's GoTo channel.
    #[serde(default, deserialize_with = "blank_as_none")]
    pub channel_nickname: Option<String>,
    /// How often the catch-up runs.
    #[serde(default = "default_catch_up_every", deserialize_with = "duration")]
    pub catch_up_every: Duration,
    /// How far back each catch-up pass looks.
    #[serde(default = "default_catch_up_window", deserialize_with = "duration")]
    pub catch_up_window: Duration,
    /// Where the first catch-up after a start begins, as a UTC time such as
    /// `2026-09-01T00:00:00Z`, for a backfill.
    #[serde(default, deserialize_with = "blank_as_none")]
    pub catch_up_from: Option<DateTime<Utc>>,
    /// The waits before each new try at a report GoTo does not have yet.
    #[serde(default, deserialize_with = "durations")]
    pub report_waits: Vec<Duration>,
    /// The waits before each new try at resolving a conversation the copy created.
    #[serde(default, deserialize_with = "durations")]
    pub resolve_waits: Vec<Duration>,
    /// The zone every note's time is shown in, an IANA name such as `America/Chicago`.
    #[serde(default, deserialize_with = "blank_as_none")]
    pub time_zone: Option<Tz>,
}

fn default_catch_up_every() -> Duration {
    CallLogOptions::default().catch_up_every
}

fn default_catch_up_window() -> Duration {
    CallLogOptions::default().catch_up_window
}

impl Settings {
    /// The hub serves GoTo's webhook under `/calls`, so a public address without it would give
    /// GoTo an address with no route, and every event would be lost.
    pub fn load() -> Result<Self, SettingsError> {
        let settings: Self = hub_settings::load("OPENWEBUI_CALLS_")?;
        if let Some(url) = &settings.public_url
            && !url.path().trim_end_matches('/').ends_with("/calls")
        {
            return Err(SettingsError::Invalid {
                name: "OPENWEBUI_CALLS_PUBLIC_URL".into(),
                reason: format!(
                    "it must end in /calls, such as {}/calls",
                    url.origin().ascii_serialization()
                ),
            });
        }
        Ok(settings)
    }

    /// The settings of the call log; a wait list left blank keeps its default.
    pub fn call_log_options(&self) -> CallLogOptions {
        let defaults = CallLogOptions::default();
        let or_default = |set: &[Duration], default: Vec<Duration>| {
            if set.is_empty() {
                default
            } else {
                set.to_vec()
            }
        };
        CallLogOptions {
            catch_up_from: self.catch_up_from,
            catch_up_every: self.catch_up_every,
            catch_up_window: self.catch_up_window,
            report_waits: or_default(&self.report_waits, defaults.report_waits),
            resolve_waits: or_default(&self.resolve_waits, defaults.resolve_waits),
            time_zone: self.time_zone.unwrap_or(defaults.time_zone),
        }
    }

    /// The address GoTo posts events to, and the channel's name; `None` when the public
    /// address, the secret or the nickname is not set, which turns the channel job off.
    pub fn channel(&self) -> Option<(SecretString, &str)> {
        let nickname = self.channel_nickname.as_deref()?;
        let secret = self.webhook_secret.as_ref()?;
        let public_url = self.public_url.as_ref()?;
        Some((
            SecretString::from(webhook_url(public_url, secret.expose_secret()).as_str()),
            nickname,
        ))
    }
}

#[cfg(test)]
mod tests;
