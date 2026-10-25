//! Makes a person a Chatwoot user, or finishes what an earlier try left half done.

mod person;

use chatwoot::Error;

pub use person::Person;

use crate::alerts::Alerts;
use crate::members::{Marker, Members};

#[derive(Debug, Clone)]
pub struct LinkPerson {
    members: Members,
    alerts: Alerts,
}

impl LinkPerson {
    pub fn new(members: Members, alerts: Alerts) -> Self {
        Self { members, alerts }
    }

    /// Makes the Chatwoot user for the person, or adopts the one that already has their email:
    /// they proved the email by signing in with ERPNext, so that user is theirs. Puts the user
    /// in the account and the inboxes, turns their alerts on, and marks them ready. A user
    /// already marked ready is left alone.
    ///
    /// # Returns
    ///
    /// The Chatwoot user's id.
    pub async fn run(&self, person: &Person) -> Result<u64, Error> {
        let members = self.members.list().await?;
        let member = members.iter().find(|member| {
            member
                .email
                .as_deref()
                .is_some_and(|email| email.eq_ignore_ascii_case(&person.email))
        });

        if let Some(member) = member
            && Marker::of(member).is_some_and(|marker| marker.ready)
        {
            return Ok(member.id);
        }

        let user_id = self
            .members
            .create_user(&person.name, &person.email)
            .await?;
        if member.is_none() {
            self.members.join_account(user_id).await?;
        }
        self.members.join_inboxes(user_id).await?;
        self.alerts.try_turn_on(user_id).await;

        let marker = Marker {
            erp_user: person.email.to_lowercase(),
            ready: true,
        };
        let existing = member.and_then(|member| member.custom_attributes.as_ref());
        self.members.mark(user_id, existing, &marker).await?;

        Ok(user_id)
    }
}
