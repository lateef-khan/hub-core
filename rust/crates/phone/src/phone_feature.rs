use std::sync::Arc;
use std::time::Duration;

use agno::AgnoClient;
use chatwoot::ChatwootClient;
use goto::GoToClient;
use hub_host::{ChatRule, FeatureNote, HostContext, Mount, StartError};
use hub_settings::{Answerer, SettingsError};
use inbox_file::InboxFile;
use open_webui::OpenWebUiClient;
use secrecy::{ExposeSecret, SecretString};

use crate::app::{App, AppOptions};
use crate::assistant::{AgnoAssistant, Assistant, OpenWebUiAssistant};
use crate::call::TITLE_PREFIX;
use crate::departments;
use crate::handoff_note;
use crate::phone_file::{PhoneFile, TransferMode};
use crate::phone_system::{GoToPhoneSystem, PhoneSystem};
use crate::settings::{ChatwootSettings, GoToSettings, OpenAiSettings, Settings};
use crate::sip::{self, OpenAiVoice};
use crate::tools;
use crate::voice_provider::VoiceProvider;

/// The phone call as a feature of the hub program.
#[derive(Debug)]
pub struct PhoneFeature;

impl PhoneFeature {
    /// OpenAI's webhook is a public route that checks a signature. The tools the model calls are
    /// private routes with no password. `open_webui` is the hub's one client, which asks as the
    /// `hub` account. `agno` is the hub's Agno client, needed only when `OPENWEBUI_PHONE_MODEL`
    /// says `agno:<agent>`.
    ///
    /// A department check that fails (GoTo did not answer) is a failed start, so the host tries it
    /// again and the other features keep running.
    pub async fn start(
        ctx: &HostContext,
        open_webui: &OpenWebUiClient,
        agno: Result<AgnoClient, SettingsError>,
    ) -> Result<Mount, StartError> {
        let settings = Settings::load()?;
        let wait = Duration::from_secs(settings.answer_wait_seconds);
        match &settings.model {
            Answerer::OpenWebUi { model } => {
                let assistant = OpenWebUiAssistant::new(open_webui.clone(), model.clone(), wait)
                    .with_fallback_models(&settings.fallback_models);
                let note = fallbacks_note(&settings.fallback_models);
                mount(ctx, &settings, assistant, note).await
            }
            Answerer::Agno { agent } => {
                let assistant = AgnoAssistant::new(agno?, agent.clone(), wait);
                let note = format!("line is answered by {}", settings.model);
                mount(ctx, &settings, assistant, note).await
            }
        }
    }
}

/// Starts the phone with `assistant`. `note` is what the log and `/health` say about who answers
/// and what is asked when it fails.
async fn mount<A: Assistant>(
    ctx: &HostContext,
    settings: &Settings,
    assistant: A,
    note: String,
) -> Result<Mount, StartError> {
    let chatwoot = ChatwootSettings::load()?;
    let phone = PhoneFile::read(&settings.file).map_err(StartError::failed)?;
    let inboxes = InboxFile::load()?;

    let phone_system: Option<Arc<dyn PhoneSystem>> = match phone.transfer.mode {
        TransferMode::Goto => Some(Arc::new(GoToPhoneSystem::new(GoToClient::new(
            GoToSettings::load()?.credentials(),
        )))),
        TransferMode::SipRefer => None,
    };
    if let Some(system) = &phone_system {
        departments::check(&phone, system.as_ref())
            .await
            .map_err(StartError::failed)?;
    }

    let voice: Arc<dyn VoiceProvider> = Arc::new(OpenAiVoice::new(OpenAiSettings::load()?.api_key));
    tracing::info!("the phone's {note}");
    let client = |token: &SecretString| {
        ChatwootClient::new(
            chatwoot.url.clone(),
            chatwoot.account_id,
            token.clone(),
            None,
        )
    };
    let phone_inbox = inboxes.phone_inbox(&client(&chatwoot.admin_token)).await?;
    let handoff_note = handoff_note::router(client(&chatwoot.admin_token), phone_inbox);
    let app = App::new(
        assistant,
        voice,
        phone_system,
        client(&chatwoot.admin_token),
        AppOptions {
            bot: client(&chatwoot.bot_token),
            phone: phone.clone(),
            phone_inbox,
            instructions: std::fs::read_to_string(&settings.instructions_file)
                .map_err(StartError::failed)?,
            greeting: std::fs::read_to_string(&settings.greeting_file)
                .map_err(StartError::failed)?
                .trim()
                .to_owned(),
            fallback_number: settings.fallback_number.clone(),
            tracker: ctx.tracker.clone(),
        },
        settings.webhook_secret.expose_secret(),
    )
    .map_err(StartError::failed)?;

    Ok(Mount {
        public: Some(sip::router(app.clone())),
        private: Some(tools::router(app).merge(handoff_note)),
        chat_rules: vec![ChatRule {
            prefix: TITLE_PREFIX,
            idle: Duration::from_secs(phone.call_chat_idle_minutes * 60),
        }],
        note: FeatureNote::new(Some(note)),
        ..Mount::default()
    })
}

/// What the log and `/health` say about the models asked when the phone's own fails.
fn fallbacks_note(models: &[String]) -> String {
    if models.is_empty() {
        "fallback models are off (OPENWEBUI_PHONE_FALLBACK_MODELS is not set)".to_owned()
    } else {
        format!(
            "fallback models are, in order: {} (OPENWEBUI_PHONE_FALLBACK_MODELS)",
            models.join(", ")
        )
    }
}
