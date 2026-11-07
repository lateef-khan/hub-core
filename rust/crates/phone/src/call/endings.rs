use std::sync::Arc;
use std::time::Duration;

use super::refer::Refer;
use super::utils::failed_transfer::failed_transfer_line;
use super::{Call, EndReason};
use crate::desk::DeskMessage;
use crate::live::AppendKind;
use crate::phone_file::TransferLine;

/// Where the phone side ends the bridge's leg at once on a transfer (`ends_on_transfer`), a
/// session still up after this is a failed one.
pub(super) const TRANSFER_WAIT: Duration = Duration::from_secs(20);

pub const CONNECTING: &str = "The caller is put through to a person right after your answer. Tell them in one short sentence that you are connecting them now.";
pub const CALL_ENDS: &str = "The call ends after this answer.";
pub const ALREADY_ENDING: &str = "The call is already ending. Answer with one short goodbye.";

impl Call {
    /// The model put the caller through to staff. The note for staff is written now; the call
    /// itself is put through once the voice has read the answer. Gives the sentence for the
    /// model.
    pub async fn request_transfer(&self, line: &TransferLine, summary: &str) -> &'static str {
        {
            let mut state = self.state();
            if state.ending.is_some() {
                return ALREADY_ENDING;
            }
            state.ending = Some(EndReason::Transferred);
            state.transfer_to = Some(line.extension.clone());
        }
        tracing::info!(
            call = self.key,
            department = line.department,
            "transfer asked for"
        );
        // Staff need the handoff note, so this waits for room instead of being dropped.
        let _ = self
            .desk
            .send(DeskMessage::Transfer {
                department: line.department.clone(),
                summary: summary.to_owned(),
            })
            .await;
        CONNECTING
    }

    /// The model asked for staff while the office was closed. The call is not put through; staff
    /// still get the handoff note, saying so.
    pub async fn note_not_put_through(&self, line: &TransferLine, summary: &str) {
        let _ = self
            .desk
            .send(DeskMessage::NotPutThrough {
                department: line.department.clone(),
                summary: summary.to_owned(),
            })
            .await;
    }

    /// The model ended the call. It hangs up once the voice has read the answer.
    pub fn request_end(&self) -> &'static str {
        {
            let mut state = self.state();
            if state.ending.is_some() {
                return ALREADY_ENDING;
            }
            state.ending = Some(EndReason::AiEnded);
        }
        tracing::info!(call = self.key, "the model ended the call");
        CALL_ENDS
    }

    /// Once an answer is read: hangs up a call the model ended, or puts a call through. `last`
    /// is the id of the answer's last append.
    pub(crate) async fn finish_ending(self: &Arc<Self>, last: Option<String>) {
        let reason = {
            let mut state = self.state();
            let reason = match state.ending {
                Some(reason @ (EndReason::AiEnded | EndReason::Transferred))
                    if !state.ending_started =>
                {
                    reason
                }
                _ => return,
            };
            state.ending_started = true;
            reason
        };
        match &last {
            Some(last) => self.quiet_after(last).await,
            None => self.wait_for_quiet().await,
        }
        // A caller who hung up while the voice was talking has nothing left to end.
        if self.is_closed() {
            return;
        }
        let extension = self.state().transfer_to.take();
        match (reason, extension) {
            (EndReason::Transferred, Some(extension)) => self.put_through(&extension).await,
            _ => self.hang_up(reason),
        }
    }

    async fn put_through(self: &Arc<Self>, extension: &str) {
        tracing::info!(call = self.key, extension, "the call is put through");
        self.refer.send_replace(Refer::InFlight);
        let failure = match self.leg.transfer(extension).await {
            Ok(()) => {
                tracing::info!(
                    call = self.key,
                    extension,
                    "the phone side took the transfer"
                );
                // Only now is the call known to be on its way to staff; its end note says so.
                self.refer.send_replace(Refer::Taken);
                if !self.leg.ends_on_transfer() {
                    // The caller has left this leg and nothing here closes the session, so the
                    // hub's part is over; a line spoken now would reach nobody.
                    self.hang_up(EndReason::Transferred);
                    return;
                }
                tokio::time::timeout(TRANSFER_WAIT, self.closed())
                    .await
                    .err()
                    .map(|_| "the call was still up after the transfer".to_owned())
            }
            Err(error) => Some(error.to_string()),
        };
        let Some(why) = failure else { return };

        tracing::warn!(call = self.key, why, "the transfer failed");
        self.refer.send_replace(Refer::Failed);
        // A caller who hung up while the refer was in flight has nobody left to tell.
        if self.is_closed() {
            return;
        }

        self.state().ending = Some(EndReason::TransferFailed);
        // The caller is told the truth about the hours: a call that failed during office hours is
        // not sent away to call in office hours.
        let line = failed_transfer_line(self.office.is_open().await);
        let last = self.out.append(AppendKind::Commentary, None, line);
        self.quiet_after(&last).await;
        self.hang_up(EndReason::TransferFailed);
    }
}
