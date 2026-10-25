use hub_settings::telemetry::Telemetry;
use secrecy::{ExposeSecret, SecretString};
use std::process::ExitCode;
use std::sync::Arc;
use std::time::Duration;

use chatwoot::ChatwootClient;
use goto::GoToClient;
use open_webui::OpenWebUiClient;
use sideband::app::{App, AppOptions};
use sideband::assistant::OpenWebUiAssistant;
use sideband::departments;
use sideband::phone_file::{PhoneFile, TransferMode};
use sideband::phone_system::{GoToPhoneSystem, PhoneSystem};
use sideband::settings::{ChatwootSettings, GoToSettings, OpenAiSettings, Settings};
use sideband::sip::{self, OpenAiSessions};
use sideband::{sweep, tools};

#[tokio::main]
async fn main() -> ExitCode {
    let _telemetry = match Telemetry::start("sideband", std::io::stdout) {
        Ok(telemetry) => telemetry,
        Err(error) => {
            eprintln!("{error}");
            return ExitCode::FAILURE;
        }
    };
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
    let chatwoot = ChatwootSettings::load()?;
    let openai = OpenAiSettings::load()?;
    let phone = PhoneFile::read(&settings.phone_file)?;

    // GoTo's keys are needed only when the program itself transfers the calls.
    let phone_system: Option<Arc<dyn PhoneSystem>> = match phone.transfer.mode {
        TransferMode::Goto => Some(Arc::new(GoToPhoneSystem::new(GoToClient::new(
            GoToSettings::load()?.credentials(),
        )))),
        TransferMode::SipRefer => None,
    };
    // A department with an extension GoTo does not have would lose its callers: GoTo answers 204
    // to such a transfer.
    if let Some(system) = &phone_system {
        departments::check(&phone, system.as_ref()).await?;
    }

    let assistant = OpenWebUiAssistant::new(
        OpenWebUiClient::new(settings.url.clone(), settings.token.clone()),
        settings.model.clone(),
        Duration::from_secs(settings.answer_wait_seconds),
    );
    let app = App::new(
        assistant,
        Arc::new(OpenAiSessions::new(openai.api_key)),
        phone_system,
        ChatwootClient::new(
            chatwoot.url,
            chatwoot.account_id,
            SecretString::from(chatwoot.admin_token.expose_secret()),
            None,
        ),
        AppOptions {
            phone: phone.clone(),
            instructions: std::fs::read_to_string(&settings.instructions_file)?,
            greeting: std::fs::read_to_string(&settings.greeting_file)?
                .trim()
                .to_owned(),
            fallback_number: settings.fallback_number.clone(),
        },
        settings.webhook_secret.expose_secret(),
        Arc::new(chrono::Utc::now),
    )?;

    tokio::spawn(sweep::run(
        app.assistant(),
        Duration::from_secs(phone.call_chat_idle_minutes * 60),
    ));

    // Only the webhook faces the internet; the tools stay on the private network.
    let tool_listener = tokio::net::TcpListener::bind(("0.0.0.0", settings.tool_port)).await?;
    let hook_listener = tokio::net::TcpListener::bind(("0.0.0.0", settings.webhook_port)).await?;
    tokio::spawn(
        axum::serve(
            tool_listener,
            tools::router(app.clone()).layer(hub_settings::telemetry::http_trace()),
        )
        .into_future(),
    );
    tracing::info!(
        webhook_port = settings.webhook_port,
        tool_port = settings.tool_port,
        "sideband is waiting for calls"
    );
    axum::serve(
        hook_listener,
        sip::router(app).layer(hub_settings::telemetry::http_trace()),
    )
    .with_graceful_shutdown(async {
        let _ = tokio::signal::ctrl_c().await;
    })
    .await?;
    Ok(())
}
