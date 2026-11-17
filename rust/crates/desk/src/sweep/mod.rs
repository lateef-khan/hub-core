//! One pass over the Chatwoot account. Turning an ERPNext user off locks them out of new
//! sign-ins at once, but their Chatwoot user stays in the account, and an open session can last
//! as long as Chatwoot lets it. So each member the program linked is checked against ERPNext:
//! when the ERPNext user is off, missing, or no longer holds any of the roles, the Chatwoot user leaves
//! the account (Chatwoot drops their inbox memberships) and is marked not ready. A person who
//! gets one of the roles back is put in the account again the next time they sign in.
//!
//! Members the program did not link, such as the administrator who set Chatwoot up, are left
//! alone.

use std::time::Duration;

use chatwoot::Error;
use tokio::time::{MissedTickBehavior, interval};

use crate::DeskInboxes;
use crate::erp::{ErpClient, ErpError};
use crate::members::{Marker, Members};
use crate::settings::Roles;

#[derive(Debug, Clone)]
pub struct Sweep {
    members: Members,
    erp: ErpClient,
    roles: Roles,
}

impl Sweep {
    pub fn new(members: Members, erp: ErpClient, roles: Roles) -> Self {
        Self {
            members,
            erp,
            roles,
        }
    }

    /// Checks every linked member and takes out those who may no longer use Chatwoot.
    ///
    /// # Returns
    ///
    /// The ids of the Chatwoot users taken out of the account.
    pub async fn run_once(&self) -> Result<Vec<u64>, Error> {
        let mut removed = Vec::new();
        for member in self.members.list().await? {
            let Some(marker) = Marker::of(&member) else {
                continue;
            };
            let user_id = member.id;
            let outcome = async {
                if self.may_use_desk(&marker.erp_user).await? {
                    return Ok(false);
                }
                // Marked first: a failed leave is tried again at the next pass, because the
                // user is still a member.
                if marker.ready {
                    let off = Marker {
                        ready: false,
                        ..marker.clone()
                    };
                    self.members
                        .mark(user_id, member.custom_attributes.as_ref(), &off)
                        .await?;
                }
                self.members.leave_account(user_id).await?;
                Ok::<_, Failure>(true)
            }
            .await;

            match outcome {
                Ok(true) => removed.push(user_id),
                Ok(false) => {}
                // ERPNext or Chatwoot could not answer: nobody is taken out on a guess.
                Err(failure) => tracing::warn!(
                    user_id,
                    %failure,
                    "could not check or remove a Chatwoot user; the next pass tries again"
                ),
            }
        }
        Ok(removed)
    }

    /// Looks the desk's inboxes up and sweeps, at once and then every `every`, for as long as the
    /// program runs. A failed pass is logged and never stops the program.
    pub async fn run_every(&self, every: Duration, inboxes: &DeskInboxes) {
        let mut ticker = interval(every);
        ticker.set_missed_tick_behavior(MissedTickBehavior::Delay);
        loop {
            ticker.tick().await;

            inboxes.refresh().await;

            match self.run_once().await {
                Ok(removed) if removed.is_empty() => {}
                Ok(removed) => tracing::info!(
                    count = removed.len(),
                    "took Chatwoot users out of the account"
                ),
                Err(error) => tracing::warn!(%error, "the sweep failed; the next pass tries again"),
            }
        }
    }

    async fn may_use_desk(&self, erp_user: &str) -> Result<bool, ErpError> {
        Ok(self
            .erp
            .user(erp_user)
            .await?
            .is_some_and(|user| user.enabled && self.roles.allows(&user.roles)))
    }
}

/// Why one member could not be checked or removed.
#[derive(Debug, thiserror::Error)]
enum Failure {
    #[error(transparent)]
    Erp(#[from] ErpError),
    #[error(transparent)]
    Chatwoot(#[from] Error),
}
