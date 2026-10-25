//! Brings the members linked before up to what the program now does when it links someone.
//! Each linked, ready member joins the inboxes, and each member of the account gets the
//! hand-off alerts turned on, once. It runs at every start; a member Chatwoot refuses to change
//! is logged and the rest go on. It never stops the start.

use crate::alerts::Alerts;
use crate::members::{Marker, Members};

#[derive(Debug, Clone)]
pub struct Backfill {
    members: Members,
    alerts: Alerts,
}

impl Backfill {
    pub fn new(members: Members, alerts: Alerts) -> Self {
        Self { members, alerts }
    }

    pub async fn run(&self) {
        let members = match self.members.list().await {
            Ok(members) => members,
            Err(error) => {
                tracing::warn!(%error, "could not bring the linked users up to date");
                return;
            }
        };

        for member in members {
            if Marker::of(&member).is_some_and(|marker| marker.ready)
                && let Err(error) = self.members.join_inboxes(member.id).await
            {
                tracing::warn!(user_id = member.id, %error, "could not add a user to the inboxes");
            }
            self.alerts.try_turn_on(member.id).await;
        }
    }
}
