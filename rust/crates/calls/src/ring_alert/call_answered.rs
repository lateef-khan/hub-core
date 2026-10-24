use std::sync::Arc;

use goto::models::{Call, CallLine};

use super::{SEEN_FOR, seen_key};
use crate::Error;
use crate::phone_desk::PhoneDesk;
use crate::seen::Seen;
use crate::staff::Staff;

/// When a member of staff answers a call from a caller whose conversation staff hold in the
/// Phone inbox, gives the conversation to them. The assignment comes after the handoff opened
/// the conversation, so Chatwoot tells the member it is theirs, and it shows in their own list.
#[derive(Debug)]
pub struct CallAnswered {
    desk: PhoneDesk,
    staff: Arc<Staff>,
    handled: Seen,
}

impl CallAnswered {
    pub fn new(desk: PhoneDesk, staff: Arc<Staff>) -> Self {
        Self {
            desk,
            staff,
            handled: Seen::new(SEEN_FOR),
        }
    }

    pub async fn on_call(&self, call: &Call) -> Result<(), Error> {
        // Staff who dial out answer nothing: the caller's own line goes straight to answered.
        let Some(number) = call.outside_number.as_deref().filter(|_| !call.outbound) else {
            return Ok(());
        };

        let unhandled: Vec<&CallLine> = call
            .lines
            .iter()
            .filter(|line| line.status == "CONNECTED")
            .filter(|line| !self.handled.contains(&seen_key(call, line)))
            .collect();
        if unhandled.is_empty() {
            return Ok(());
        }
        // With no open conversation yet, the next event of the call looks again.
        let Some(conversation) = self.desk.open_conversation(number).await? else {
            return Ok(());
        };

        for line in unhandled {
            if let Some(member) = self.staff.find(&line.line_id).await? {
                self.desk.assign_agent(conversation.id, member.id).await?;
                tracing::info!(
                    "Call {} was answered; conversation {} assigned to staff {}.",
                    call.id,
                    conversation.id,
                    member.id
                );
            }
            self.handled.insert(seen_key(call, line));
        }
        Ok(())
    }
}
