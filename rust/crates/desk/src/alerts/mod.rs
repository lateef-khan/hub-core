//! Turns on, for a Chatwoot user, what tells staff of a hand-off: the push for a new
//! conversation, a mention and an assignment, and the sound for a conversation nobody holds.
//! A new user gets none of these, so a hand-off would reach nobody. The user may turn any of it
//! off again: the program marks a user it did this for and never does it twice.
//!
//! Chatwoot has no call to change another user's settings, and both calls that set these
//! replace the whole value, so each reads what the user has and keeps it, and the calls are
//! made as the user, with the token the Platform App gives for a user it made.

mod utils;

use chatwoot::models::NotificationSettings;
use chatwoot::{ChatwootClient, Error};
use secrecy::ExposeSecret;
use utils::audio_with::audio_with;

const PUSH_FLAGS: [&str; 3] = [
    "push_conversation_creation",
    "push_conversation_mention",
    "push_conversation_assignment",
];

/// The user setting that marks a user the program has turned alerts on for. It is not a
/// Chatwoot setting, so it lives in `extra`, which Chatwoot keeps as it is.
const APPLIED_SETTING: &str = "hub_alerts_applied";

#[derive(Debug, Clone)]
pub struct Alerts {
    chatwoot: ChatwootClient,
}

impl Alerts {
    /// `chatwoot` must carry the Platform App's token.
    pub fn new(chatwoot: ChatwootClient) -> Self {
        Self { chatwoot }
    }

    /// Turns the alerts on for one user, once. `false` when the program did it before, or
    /// Chatwoot gave no token.
    pub async fn turn_on(&self, user_id: u64) -> Result<bool, Error> {
        let token = self.chatwoot.platform().user_token(user_id).await?;
        if token.access_token.expose_secret().is_empty() {
            tracing::warn!(
                user_id,
                "Chatwoot gave no access token, so the alerts were not turned on"
            );
            return Ok(false);
        }
        let user = self.chatwoot.acting_as(token.access_token);

        let mut settings = user.profile().get().await?.ui_settings;
        if settings
            .extra
            .get(APPLIED_SETTING)
            .and_then(|applied| applied.as_bool())
            == Some(true)
        {
            return Ok(false);
        }

        let notifications = user.notification_settings().get().await?;
        let missing: Vec<&str> = PUSH_FLAGS
            .into_iter()
            .filter(|flag| {
                !notifications
                    .selected_push_flags
                    .iter()
                    .any(|set| set == flag)
            })
            .collect();
        if !missing.is_empty() {
            let mut push = notifications.selected_push_flags.clone();
            push.extend(missing.into_iter().map(str::to_owned));
            user.notification_settings()
                .update(&NotificationSettings {
                    selected_email_flags: notifications.selected_email_flags,
                    selected_push_flags: push,
                })
                .await?;
        }

        settings.enable_audio_alerts = Some(audio_with(settings.enable_audio_alerts.as_deref()));
        // The one place a raw JSON value is kept: the program's own flag has no typed field.
        settings.extra.insert(APPLIED_SETTING.into(), true.into());
        user.profile().update_ui_settings(&settings).await?;

        Ok(true)
    }

    /// Turns the alerts on for one user, and goes on when Chatwoot refuses: a user's alerts
    /// are not worth stopping a sign-in for. A user the Platform App did not make is refused.
    pub async fn try_turn_on(&self, user_id: u64) {
        match self.turn_on(user_id).await {
            Ok(true) => tracing::info!(user_id, "turned on the hand-off alerts"),
            Ok(false) => {}
            Err(error) => tracing::warn!(
                user_id,
                %error,
                "could not turn on the hand-off alerts; a user the Platform App did not make cannot be changed this way"
            ),
        }
    }
}
