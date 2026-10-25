use hub_settings::telemetry::Telemetry;
use std::process::ExitCode;
use std::sync::Arc;
use std::time::Duration;

use chatwoot::ChatwootClient;
use glue::app::{App, AppOptions};
use glue::assistant::OpenWebUiAssistant;
use glue::settings::{ChatwootSettings, Settings};
use glue::{sweep, webhook};
use open_webui::OpenWebUiClient;

#[tokio::main]
async fn main() -> ExitCode {
    let _telemetry = match Telemetry::start("glue", std::io::stdout) {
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

    let client = |token: &secrecy::SecretString| {
        ChatwootClient::new(
            chatwoot.url.clone(),
            chatwoot.account_id,
            token.clone(),
            None,
        )
    };
    let assistant = OpenWebUiAssistant::new(
        OpenWebUiClient::new(settings.url.clone(), settings.token.clone()),
        settings.model.clone(),
        Duration::from_secs(settings.answer_wait_seconds),
    );
    let app = App::new(
        assistant,
        client(&chatwoot.admin_token),
        client(&chatwoot.bot_token),
        AppOptions {
            website_inbox: settings.website_inbox,
            hours_inbox: settings.hours_inbox,
            chat_idle: Duration::from_secs(settings.chat_idle_minutes * 60),
        },
        Arc::new(chrono::Utc::now),
    );
    tokio::spawn(sweep::run(app.clone()));

    let listener = tokio::net::TcpListener::bind(("0.0.0.0", settings.port)).await?;
    tracing::info!(port = settings.port, "glue is listening");
    axum::serve(
        listener,
        webhook::router(app).layer(hub_settings::telemetry::http_trace()),
    )
    .with_graceful_shutdown(async {
        let _ = tokio::signal::ctrl_c().await;
    })
    .await?;
    Ok(())
}
