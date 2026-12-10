//! Dev tool: scripted callers on direct GPT-Live sessions, served by the same call code as a
//! real call. It talks to the real Open WebUI model and to OpenAI. The engine is the hub
//! program's own, which links a second one and so needs a default named. A test call is put
//! through by closing its session, so no phone system is needed.

use secrecy::{ExposeSecret, SecretString};
use std::path::PathBuf;
use std::process::ExitCode;
use std::sync::Arc;
use std::time::Duration;

use chatwoot::ChatwootClient;
use hub_settings::Answerer;
use inbox_file::InboxFile;
use open_webui::{OpenWebUiClient, Users};
use phone::app::{App, AppOptions, new_key};
use phone::assistant::OpenWebUiAssistant;
use phone::phone_file::{PhoneFile, TransferMode};
use phone::phone_system::PhoneSystem;
use phone::scripted_caller::{CallerOptions, NoPhoneSystem, parse_scripts, run_scripted_call};
use phone::settings::{ChatwootSettings, OpenAiSettings, Settings};
use phone::sip::OpenAiVoice;
use phone::tools;
use serde::Deserialize;
use tokio_util::task::TaskTracker;
use url::Url;

/// The hub's Open WebUI account, by the names the hub program reads.
#[derive(Debug, Deserialize)]
struct OpenWebUiSettings {
    url: Url,
    token: SecretString,
    /// The password the socket signs in with.
    password: SecretString,
}

#[derive(Debug, Deserialize)]
struct CallerSettings {
    /// One call per script, such as `console,price,person;console,bye`.
    scripts: String,
    /// The folder of the `.pcm` lines.
    audio_dir: PathBuf,
    /// How many times the scripts are played.
    #[serde(default = "one")]
    calls: usize,
    /// The port of the tools the model calls. Open WebUI's phone tool must point at it.
    #[serde(default = "tool_port")]
    tool_port: u16,
}

fn tool_port() -> u16 {
    8790
}

fn one() -> usize {
    1
}

#[tokio::main]
async fn main() -> ExitCode {
    let _ = rustls::crypto::aws_lc_rs::default_provider().install_default();
    tracing_subscriber::fmt()
        .with_target(false)
        .with_ansi(false)
        .init();
    match run().await {
        Ok(()) => ExitCode::SUCCESS,
        Err(error) => {
            tracing::error!("{error}");
            ExitCode::FAILURE
        }
    }
}

async fn run() -> Result<(), Box<dyn std::error::Error>> {
    let settings = Settings::load()?;
    let open_webui: OpenWebUiSettings = hub_settings::load("OPENWEBUI_HUB_")?;
    let chatwoot = ChatwootSettings::load()?;
    let openai = OpenAiSettings::load()?;
    let caller: CallerSettings = hub_settings::load("OPENWEBUI_TEST_CALLER_")?;
    let phone = PhoneFile::read(&settings.file)?;
    let scripts = parse_scripts(&caller.scripts);
    if scripts.is_empty() {
        return Err("OPENWEBUI_TEST_CALLER_SCRIPTS has no script".into());
    }

    let phone_system: Option<Arc<dyn PhoneSystem>> = match phone.transfer.mode {
        TransferMode::Goto => Some(Arc::new(NoPhoneSystem)),
        TransferMode::SipRefer => None,
    };
    let instructions = std::fs::read_to_string(&settings.instructions_file)?;
    let Answerer::OpenWebUi { model } = &settings.model else {
        return Err(format!(
            "the test caller asks an Open WebUI model, and OPENWEBUI_PHONE_MODEL names {}",
            settings.model
        )
        .into());
    };
    let assistant = OpenWebUiAssistant::new(
        OpenWebUiClient::new(open_webui.url, open_webui.token)
            .with_socket_login(Users::service_account_email("hub"), open_webui.password),
        model.clone(),
        Duration::from_secs(settings.answer_wait_seconds),
    );
    let options = CallerOptions {
        openai_key: openai.api_key.clone(),
        audio_dir: caller.audio_dir,
        number: settings.fallback_number.clone(),
        instructions: instructions.clone(),
    };
    let client = |token: &SecretString| {
        ChatwootClient::new(
            chatwoot.url.clone(),
            chatwoot.account_id,
            token.clone(),
            None,
        )
    };
    let phone_inbox = InboxFile::load()?
        .phone_inbox(&client(&chatwoot.admin_token))
        .await?;
    let app = App::new(
        assistant,
        Arc::new(OpenAiVoice::new(openai.api_key)),
        phone_system,
        client(&chatwoot.admin_token),
        AppOptions {
            bot: client(&chatwoot.bot_token),
            phone,
            phone_inbox,
            instructions,
            greeting: std::fs::read_to_string(&settings.greeting_file)?
                .trim()
                .to_owned(),
            fallback_number: settings.fallback_number.clone(),
            tracker: TaskTracker::new(),
        },
        settings.webhook_secret.expose_secret(),
    )?;

    let tool_listener = tokio::net::TcpListener::bind(("0.0.0.0", caller.tool_port)).await?;
    tokio::spawn(axum::serve(tool_listener, tools::router(app.clone())).into_future());

    for round in 1..=caller.calls {
        for script in &scripts {
            let key = new_key();
            tracing::info!(call = key, round, script = script.join(","), "calling");
            run_scripted_call(&app, key, script.clone(), &options).await?;
        }
    }
    Ok(())
}
