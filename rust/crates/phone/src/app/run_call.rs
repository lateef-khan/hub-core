use std::sync::Arc;
use std::time::Duration;

use tokio::sync::mpsc;
use uuid::Uuid;

use super::App;
use super::app_office::AppOffice;
use crate::assistant::Assistant;
use crate::brief;
use crate::call::{Call, Leg, caller_number};
use crate::desk;
use crate::live::Connection;
use crate::phone_file::TransferMode;
use crate::sip::{Incoming, SipError, SipLeg, TransferVia, bridge_host};

/// The caller hears the phone ring until the call is accepted, so the brief gets this long.
const BRIEF_WAIT: Duration = Duration::from_secs(3);

/// Messages waiting for Chatwoot. A call says far fewer lines than this while Chatwoot is up.
const DESK_LIMIT: usize = 256;

impl<A: Assistant> App<A> {
    /// Answers a ringing call and serves it to its end.
    pub(crate) async fn run_sip_call(self: Arc<Self>, incoming: Incoming) -> Result<(), SipError> {
        let key = new_key();
        let from = incoming.from_user();
        tracing::info!(call = key, call_id = incoming.call_id, "incoming call");
        let number = caller_number(from.as_deref(), &self.options.fallback_number);

        let instructions = match self.brief_for(&number).await {
            Some(brief) => format!("{}\n\n{brief}", self.options.instructions),
            None => self.options.instructions.clone(),
        };
        self.voice.accept(&incoming.call_id, &instructions).await?;
        let connection = match self.voice.attach(&incoming.call_id).await {
            Ok(connection) => connection,
            Err(error) => {
                // The caller is on the line with nobody to talk to.
                let _ = self.voice.hang_up(&incoming.call_id).await;
                return Err(error);
            }
        };

        let leg = SipLeg {
            voice: self.voice.clone(),
            call_id: incoming.call_id.clone(),
            via: self.transfer_via(&incoming),
        };
        self.serve_call(key, number, connection, Arc::new(leg), |_| {})
            .await;
        Ok(())
    }

    /// Serves a call whose session is open to its end: the call is written into Chatwoot, the
    /// greeting is said, and the call is listed while it is up. `on_start` gets the call before
    /// the first event is read.
    pub async fn serve_call(
        self: &Arc<Self>,
        key: String,
        number: String,
        connection: Connection,
        leg: Arc<dyn Leg>,
        on_start: impl FnOnce(&Arc<Call>),
    ) {
        let (desk_queue, to_write) = mpsc::channel(DESK_LIMIT);
        let writer = tokio::spawn(desk::write(
            self.chatwoot.clone(),
            self.options.bot.clone(),
            self.options.phone.chatwoot.phone_inbox,
            number,
            key.clone(),
            to_write,
        ));
        let call = Call::new(
            key.clone(),
            connection.outbox,
            desk_queue,
            leg,
            Arc::new(AppOffice(self.clone())),
        );
        self.calls.lock().await.insert(key.clone(), call.clone());

        call.greet(&self.options.greeting);
        on_start(&call);
        call.serve(&self.assistant, connection.events).await;

        self.calls.lock().await.remove(&key);
        // The writer stops at the end note, so this waits for Chatwoot to have the whole call.
        let _ = writer.await;
    }

    /// What the voice is told about this caller's earlier handoff, if anything. Chatwoot being
    /// slow or down never keeps a call from being answered.
    async fn brief_for(&self, number: &str) -> Option<String> {
        let found = tokio::time::timeout(
            BRIEF_WAIT,
            brief::find(
                &self.chatwoot,
                self.options.phone.chatwoot.phone_inbox,
                number,
            ),
        )
        .await;
        match found {
            Ok(Ok(brief)) => brief,
            Ok(Err(error)) => {
                tracing::warn!(%error, "no brief: Chatwoot could not be read");
                None
            }
            Err(_) => {
                tracing::warn!("no brief: Chatwoot took too long");
                None
            }
        }
    }

    fn transfer_via(&self, incoming: &Incoming) -> TransferVia {
        match (self.options.phone.transfer.mode, &self.phone_system) {
            (TransferMode::Goto, Some(phone)) => TransferVia::Goto {
                phone: phone.clone(),
                goto_call_id: incoming.header("x-goto-call-id").map(str::to_owned),
            },
            _ => TransferVia::SipRefer {
                host: bridge_host(
                    self.options.phone.transfer.refer_host.as_deref(),
                    incoming.from_host(),
                ),
            },
        }
    }
}

/// A new call key.
pub fn new_key() -> String {
    Uuid::new_v4().simple().to_string()[..12].to_owned()
}
