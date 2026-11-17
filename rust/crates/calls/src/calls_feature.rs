use std::sync::Arc;

use chatwoot::ChatwootClient;
use goto::GoToClient;
use hub_host::{HostContext, Job, Mount, StartError};
use inbox_file::InboxFile;
use tokio::sync::oneshot;

use crate::call_log::{CallLog, CallLogCatchUp, CallLogCopier, CallLogQueue};
use crate::channel::ChannelKeeper;
use crate::event_queue::EventQueue;
use crate::event_reader::EventReader;
use crate::pause::Pause;
use crate::phone_desk::PhoneDesk;
use crate::ring_alert::{CallAnswered, RingAlert};
use crate::settings::{ChatwootSettings, GoToSettings, Settings};
use crate::staff::Staff;
use crate::webhook::{self, WebhookState};
use crate::{CompanyLines, system_clock};

/// The call log, the ring alerts and GoTo's webhook as a feature of the hub program.
#[derive(Debug)]
pub struct CallsFeature;

impl CallsFeature {
    /// GoTo's webhook is a public route: the secret in its path is the only proof a post came
    /// from GoTo. The loops that read the events, copy the calls and keep the channel are jobs.
    pub async fn start(_ctx: &HostContext) -> Result<Mount, StartError> {
        let settings = Settings::load()?;
        let chatwoot = ChatwootSettings::load()?;
        let goto_settings = GoToSettings::load()?;
        let inboxes = InboxFile::load()?;

        let goto = GoToClient::new(goto_settings.credentials());
        let client = |token: &secrecy::SecretString| {
            ChatwootClient::new(
                chatwoot.url.clone(),
                chatwoot.account_id,
                token.clone(),
                None,
            )
        };
        let service = client(&chatwoot.admin_token);
        let phone_inbox = inboxes.phone_inbox(&service).await?;
        let desk = PhoneDesk::new(service.clone(), client(&chatwoot.bot_token), phone_inbox);
        let staff = Arc::new(Staff::new(goto.clone(), service));

        let events = Arc::new(EventQueue::new(EventQueue::CAPACITY));
        let call_log_queue = settings.enabled.then(|| Arc::new(CallLogQueue::new()));
        let reader = Arc::new(EventReader::new(
            events.clone(),
            call_log_queue.clone(),
            RingAlert::new(desk.clone(), staff.clone(), settings.fallback_team_id),
            CallAnswered::new(desk.clone(), staff),
        ));
        let mut jobs = vec![Job::forever("event-reader", move || {
            let reader = reader.clone();
            async move { reader.run().await }
        })];

        if let Some(queue) = call_log_queue {
            let options = settings.call_log_options();
            let copier = CallLogCopier::new(
                goto.clone(),
                Arc::new(CompanyLines::new(goto.clone())),
                desk,
                options.clone(),
                Pause::real(),
            );
            let call_log = Arc::new(CallLog::new(queue.clone(), copier));
            jobs.push(Job::forever("call-log", move || {
                let call_log = call_log.clone();
                async move { call_log.run().await }
            }));
            let catch_up = Arc::new(CallLogCatchUp::new(
                goto.clone(),
                queue,
                options,
                system_clock(),
            ));
            jobs.push(Job::forever("catch-up", move || {
                let catch_up = catch_up.clone();
                async move { catch_up.run().await }
            }));
        } else {
            tracing::info!("The call log is off: set OPENWEBUI_CALLS_ENABLED=true to turn it on.");
        }

        match settings.channel() {
            Some((webhook_url, nickname)) => {
                let keeper = Arc::new(ChannelKeeper::new(
                    goto,
                    nickname.to_owned(),
                    webhook_url,
                    goto_settings.account_key,
                ));
                jobs.push(Job::forever("channel-keeper", move || {
                    let keeper = keeper.clone();
                    async move {
                        // The routes are in place before the host starts any job, so the web server
                        // is already answering the check GoTo makes.
                        let (listening, is_listening) = oneshot::channel();
                        let _ = listening.send(());
                        keeper.run(is_listening).await;
                    }
                }));
            }
            None => tracing::info!(
                "The GoTo channel job is off: set OPENWEBUI_CALLS_PUBLIC_URL, OPENWEBUI_CALLS_WEBHOOK_SECRET and OPENWEBUI_CALLS_CHANNEL_NICKNAME to turn it on."
            ),
        }

        Ok(Mount {
            public: Some(webhook::router(WebhookState {
                secret: settings.webhook_secret,
                queue: events,
            })),
            jobs,
            ..Mount::default()
        })
    }
}
