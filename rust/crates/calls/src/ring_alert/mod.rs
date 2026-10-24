//! Tells staff when a caller who asked for a person is on the phone, and gives the conversation
//! to whoever answers.

mod call_answered;
mod utils;

use std::time::Duration;

use chatwoot::models::Conversation;
use goto::models::{Call, CallLine};
use std::sync::Arc;

pub use call_answered::CallAnswered;

use crate::Error;
use crate::phone_desk::PhoneDesk;
use crate::seen::Seen;
use crate::staff::{Staff, StaffMember};
use crate::utils::display_phone;
use utils::lines_to_tell::lines_to_tell;
use utils::ring_note::{mention_team, mention_user, write};

/// How long a line in a call is remembered as done. GoTo sends a ring on two or more events.
pub const SEEN_FOR: Duration = Duration::from_secs(2 * 3600);

/// When a staff phone rings with a caller who asked for a person, posts a private note in the
/// caller's open conversation in the Phone inbox that mentions whoever's phone it is.
#[derive(Debug)]
pub struct RingAlert {
    desk: PhoneDesk,
    staff: Arc<Staff>,
    fallback_team_id: Option<u64>,
    told: Seen,
}

impl RingAlert {
    pub fn new(desk: PhoneDesk, staff: Arc<Staff>, fallback_team_id: Option<u64>) -> Self {
        Self {
            desk,
            staff,
            fallback_team_id,
            told: Seen::new(SEEN_FOR),
        }
    }

    pub async fn on_call(&self, call: &Call) -> Result<(), Error> {
        let untold: Vec<&CallLine> = lines_to_tell(call)
            .into_iter()
            .filter(|line| !self.told.contains(&seen_key(call, line)))
            .collect();
        if untold.is_empty() {
            return Ok(());
        }

        if let Some(number) = &call.outside_number
            && let Some(conversation) = self.desk.open_conversation(number).await?
        {
            let mentions = self.mentions(&untold, &conversation).await?;
            let note = write(
                call.outbound,
                &display_phone(number),
                conversation.id,
                &mentions,
            );
            self.desk.post_note(conversation.id, &note, None).await?;
            tracing::info!(
                "Posted the ring note for call {} in conversation {} with {} mentions.",
                call.id,
                conversation.id,
                mentions.len()
            );
        }

        for line in untold {
            self.told.insert(seen_key(call, line));
        }
        Ok(())
    }

    /// The staff whose line it is, matched from their GoTo email to a member of the account.
    /// When none match, the conversation's team, and then the fallback team. When there is no
    /// such team either, nobody: the note still goes.
    async fn mentions(
        &self,
        ringing: &[&CallLine],
        conversation: &Conversation,
    ) -> Result<Vec<String>, Error> {
        let mut mentioned: Vec<StaffMember> = Vec::new();
        for line in ringing {
            if let Some(member) = self.staff.find(&line.line_id).await?
                && !mentioned.contains(&member)
            {
                mentioned.push(member);
            }
        }
        if !mentioned.is_empty() {
            return Ok(mentioned
                .iter()
                .map(|member| mention_user(member.id, &member.name))
                .collect());
        }

        if let Some(team) = conversation
            .meta
            .as_ref()
            .and_then(|meta| meta.team.as_ref())
        {
            return Ok(vec![mention_team(
                team.id,
                team.name.as_deref().unwrap_or_default(),
            )]);
        }
        let Some(team_id) = self.fallback_team_id else {
            return Ok(Vec::new());
        };
        Ok(self
            .desk
            .teams()
            .await?
            .iter()
            .find(|team| team.id == team_id)
            .map(|team| {
                vec![mention_team(
                    team.id,
                    team.name.as_deref().unwrap_or_default(),
                )]
            })
            .unwrap_or_default())
    }
}

pub(crate) fn seen_key(call: &Call, line: &CallLine) -> String {
    format!("{}:{}", call.id, line.line_id)
}
