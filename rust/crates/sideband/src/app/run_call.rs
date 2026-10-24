use std::sync::Arc;

use tokio::sync::mpsc;
use uuid::Uuid;

use super::App;
use crate::assistant::Assistant;
use crate::call::{Call, caller_number};
use crate::desk;
use crate::sip::{Incoming, SipError, SipLeg};

impl<A: Assistant> App<A> {
    /// Answers a ringing call and serves it to its end.
    pub(crate) async fn run_sip_call(self: Arc<Self>, incoming: Incoming) -> Result<(), SipError> {
        let key = Uuid::new_v4().simple().to_string()[..12].to_owned();
        let from = incoming.from_user();
        tracing::info!(call = key, call_id = incoming.call_id, "incoming call");

        self.sessions
            .accept(&incoming.call_id, &self.options.instructions)
            .await?;
        let connection = match self.sessions.attach(&incoming.call_id).await {
            Ok(connection) => connection,
            Err(error) => {
                // The caller is on the line with nobody to talk to.
                let _ = self.sessions.hang_up(&incoming.call_id).await;
                return Err(error);
            }
        };

        let number = caller_number(from.as_deref(), &self.options.fallback_number);
        let (desk_queue, to_write) = mpsc::unbounded_channel();
        let writer = tokio::spawn(desk::write(
            self.chatwoot.clone(),
            self.options.phone_inbox,
            number,
            key.clone(),
            to_write,
        ));
        let call = Call::new(
            key.clone(),
            connection.outbox,
            desk_queue,
            Arc::new(SipLeg {
                sessions: self.sessions.clone(),
                call_id: incoming.call_id.clone(),
            }),
        );
        self.calls.lock().await.insert(key.clone(), call.clone());

        call.greet(&self.options.greeting);
        call.serve(&self.assistant, connection.events).await;

        self.calls.lock().await.remove(&key);
        // The writer stops at the end note, so this waits for Chatwoot to have the whole call.
        let _ = writer.await;
        Ok(())
    }
}
