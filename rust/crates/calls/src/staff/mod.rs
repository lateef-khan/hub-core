mod staff_member;

use std::collections::HashMap;
use std::time::Duration;

use chatwoot::ChatwootClient;
use goto::GoToClient;

use crate::Error;
use crate::timed_cache::TimedCache;

pub use staff_member::StaffMember;

/// Finds the Chatwoot user behind a phone line: the line's owner in GoTo, matched by email to a
/// member of the account. A member is a person who may use Chatwoot; the desk program takes
/// anyone who may not out of the account.
///
/// The whole GoTo account is read at once and kept in this program's memory for an hour, so a
/// line added since is unknown until then. The emails are never written anywhere.
#[derive(Debug)]
pub struct Staff {
    goto: GoToClient,
    chatwoot: ChatwootClient,
    line_emails: TimedCache<HashMap<String, String>>,
}

impl Staff {
    pub fn new(goto: GoToClient, chatwoot: ChatwootClient) -> Self {
        Self {
            goto,
            chatwoot,
            line_emails: TimedCache::new(Duration::from_secs(3600)),
        }
    }

    /// The member of staff whose line it is, or `None` when the line has no owner or the
    /// owner is no member of the account.
    pub async fn find(&self, line_id: &str) -> Result<Option<StaffMember>, Error> {
        let emails = self
            .line_emails
            .get_or_load(|| async {
                let owners = self.goto.users().line_owners().await?;
                let emails = self.goto.users().emails().await?;
                Ok::<_, goto::Error>(
                    owners
                        .into_iter()
                        .filter_map(|owner| {
                            let email = emails.get(&owner.user_key)?;
                            Some((owner.line_id, email.clone()))
                        })
                        .collect(),
                )
            })
            .await?;
        let Some(email) = emails.get(line_id).filter(|email| !email.is_empty()) else {
            return Ok(None);
        };
        let member = self.chatwoot.platform().find_user_by_email(email).await?;
        Ok(member.map(|user| StaffMember {
            id: user.id,
            name: user.name.unwrap_or_default(),
        }))
    }
}
