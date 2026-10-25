use hub_settings::telemetry::Telemetry;
use std::process::ExitCode;
use std::sync::Arc;
use std::time::{Duration, Instant};

use chatwoot::ChatwootClient;
use desk::backfill::Backfill;
use desk::members::Members;
use desk::settings::{ChatwootSettings, Settings};
use desk::sign_in::SignIn;
use desk::sweep::Sweep;
use desk::{Alerts, ErpClient, LinkPerson, OpenGuard};

#[tokio::main]
async fn main() -> ExitCode {
    let _telemetry = match Telemetry::start("desk", std::io::stdout) {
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
    let chatwoot_settings = ChatwootSettings::load()?;

    let chatwoot = ChatwootClient::new(
        chatwoot_settings.url.clone(),
        chatwoot_settings.account_id,
        chatwoot_settings.admin_token.clone(),
        Some(chatwoot_settings.platform_token.clone()),
    );
    let members = Members::new(chatwoot.clone(), settings.inbox_ids());
    let alerts = Alerts::new(chatwoot);

    let backfill = Backfill::new(members.clone(), alerts.clone());
    tokio::spawn(async move { backfill.run().await });

    let sweep = Sweep::new(
        members.clone(),
        ErpClient::new(
            settings.erp_url.clone(),
            settings.erp_api_key.clone(),
            settings.erp_api_secret.clone(),
        ),
        settings.role.clone(),
    );
    let every = Duration::from_secs(settings.sweep_every.max(1) * 60);
    tokio::spawn(async move { sweep.run_every(every).await });

    let sign_in = SignIn::new(
        &settings,
        LinkPerson::new(members.clone(), alerts),
        members,
        OpenGuard::new(Arc::new(Instant::now)),
    );

    let listener = tokio::net::TcpListener::bind(("0.0.0.0", settings.port)).await?;
    tracing::info!(port = settings.port, "desk is listening");
    axum::serve(
        listener,
        sign_in
            .router()
            .layer(hub_settings::telemetry::http_trace()),
    )
    .with_graceful_shutdown(async {
        let _ = tokio::signal::ctrl_c().await;
    })
    .await?;
    Ok(())
}
