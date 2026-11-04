use std::sync::Arc;

use tokio::time::Instant;

use super::{Call, EndReason};
use crate::live::AppendKind;

const STILL_THERE: &str = "Are you still there?";
const QUIET_GOODBYE: &str = "I can't hear anyone, so I'll end the call now. Goodbye.";

impl Call {
    /// Asks a line that has gone silent whether anyone is there. It is asked once; the caller's
    /// next words let it be asked again.
    pub(crate) fn ask_if_still_there(&self) {
        self.state().nudged_at = Some(Instant::now());
        tracing::info!(
            call = self.key,
            "the line is silent; the voice asks if anyone is there"
        );
        self.out.append(AppendKind::Commentary, None, STILL_THERE);
    }

    /// Says goodbye to a line that stayed silent, and hangs up once the voice has said it.
    pub(crate) fn say_goodbye_and_hang_up(self: &Arc<Self>) {
        self.state().ending.get_or_insert(EndReason::WentQuiet);
        tracing::info!(
            call = self.key,
            "the line stayed silent; the voice says goodbye"
        );
        let last = self.out.append(AppendKind::Commentary, None, QUIET_GOODBYE);
        let call = self.clone();
        tokio::spawn(async move {
            call.quiet_after(&last).await;
            if !call.is_closed() {
                call.hang_up(EndReason::WentQuiet);
            }
        });
    }
}
