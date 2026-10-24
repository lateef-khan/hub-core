use std::process::ExitCode;
use std::sync::Arc;
use std::time::Duration;

use chatwoot::ChatwootClient;
use open_webui::OpenWebUiClient;
use sideband::app::{App, AppOptions};
use sideband::assistant::OpenWebUiAssistant;
use sideband::phone_file::PhoneFile;
use sideband::settings::{ChatwootSettings, OpenAiSettings, Settings};
use sideband::sip::{self, OpenAiSessions};
use sideband::tools;

#[tokio::main]
async fn main() -> ExitCode {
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
    let chatwoot = ChatwootSettings::load()?;
    let openai = OpenAiSettings::load()?;
    let phone = PhoneFile::read(&settings.phone_file)?;

    let assistant = OpenWebUiAssistant::new(
        OpenWebUiClient::new(settings.url.clone(), settings.token.clone()),
        settings.model.clone(),
        Duration::from_secs(settings.answer_wait_seconds),
    );
    let app = App::new(
        assistant,
        Arc::new(OpenAiSessions::new(openai.api_key)),
        ChatwootClient::new(
            chatwoot.url,
            chatwoot.account_id,
            chatwoot::Secret::new(chatwoot.admin_token.expose()),
            None,
        ),
        AppOptions {
            phone_inbox: phone.chatwoot.phone_inbox,
            hours_inbox: Some(phone.chatwoot.hours_inbox),
            instructions: std::fs::read_to_string(&settings.instructions_file)?,
            greeting: std::fs::read_to_string(&settings.greeting_file)?
                .trim()
                .to_owned(),
            fallback_number: settings.fallback_number.clone(),
        },
        settings.webhook_secret.expose(),
        Arc::new(chrono::Utc::now),
    )?;

    // Only the webhook faces the internet; the tools stay on the private network.
    let tool_listener = tokio::net::TcpListener::bind(("0.0.0.0", settings.tool_port)).await?;
    let hook_listener = tokio::net::TcpListener::bind(("0.0.0.0", settings.webhook_port)).await?;
    tokio::spawn(axum::serve(tool_listener, tools::router(app.clone())).into_future());
    tracing::info!(
        webhook_port = settings.webhook_port,
        tool_port = settings.tool_port,
        "sideband is waiting for calls"
    );
    axum::serve(hook_listener, sip::router(app))
        .with_graceful_shutdown(async {
            let _ = tokio::signal::ctrl_c().await;
        })
        .await?;
    Ok(())
}
