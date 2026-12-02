use std::sync::Arc;
use std::time::{Duration, Instant};

use chatwoot::ChatwootClient;
use hub_host::{HostContext, Job, Mount, StartError};
use inbox_file::InboxFile;

use crate::members::Members;
use crate::settings::{ChatwootSettings, Settings};
use crate::sign_in::SignIn;
use crate::sign_out_chat::SignOutChat;
use crate::sweep::Sweep;
use crate::{Alerts, DeskInboxes, ErpClient, LinkPerson, OpenGuard};

/// Staff sign-in as a feature of the hub program.
#[derive(Debug)]
pub struct DeskFeature;

impl DeskFeature {
    /// The sign-in routes and the sign-out page are public: staff reach them from their browsers, and
    /// the ERP sends them back. The sweep that takes out those who lost access is a job. New staff
    /// are put in every inbox of the company's inbox file that Chatwoot has once by its name,
    /// looked up at the start and at each sweep. Sign-in does not need an inbox, so an inbox it
    /// cannot match, or a Chatwoot that does not answer, only leaves a note.
    pub async fn start(_ctx: &HostContext) -> Result<Mount, StartError> {
        let settings = Settings::load()?;
        let chatwoot_settings = ChatwootSettings::load()?;
        let inbox_file = InboxFile::load()?;

        let chatwoot = ChatwootClient::new(
            chatwoot_settings.url.clone(),
            chatwoot_settings.account_id,
            chatwoot_settings.admin_token.clone(),
            Some(chatwoot_settings.platform_token),
        );
        let members = Members::new(chatwoot.clone());
        let inboxes = DeskInboxes::new(inbox_file, chatwoot.clone(), members.clone());
        inboxes.refresh().await;
        let alerts = Alerts::new(chatwoot);

        let erp = ErpClient::new(
            settings.erp_url.clone(),
            &settings.erp_api_key,
            &settings.erp_api_secret,
        )
        .map_err(|error| {
            StartError::Off(format!(
                "OPENWEBUI_DESK_ERP_API_KEY or OPENWEBUI_DESK_ERP_API_SECRET: {error}"
            ))
        })?;
        let note = inboxes.note();
        let sweep = Sweep::new(members.clone(), erp, settings.roles.clone());
        let every = Duration::from_secs(settings.sweep_every.max(1) * 60);

        let sign_in = SignIn::new(
            &settings,
            LinkPerson::new(members.clone(), alerts),
            members,
            OpenGuard::new(Arc::new(Instant::now)),
        );
        Ok(Mount {
            public: Some(sign_in.router().merge(SignOutChat::router())),
            jobs: vec![Job::forever("sweep", move || {
                let sweep = sweep.clone();
                let inboxes = inboxes.clone();
                async move { sweep.run_every(every, &inboxes).await }
            })],
            note,
            ..Mount::default()
        })
    }
}
