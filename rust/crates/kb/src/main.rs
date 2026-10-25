use hub_settings::telemetry::Telemetry;
use std::process::ExitCode;
use std::sync::Arc;

use kb::config::Config;
use kb::qdrant::QdrantStore;
use kb::search::Searcher;
use kb::server::{HttpOptions, router};
use kb::settings::{Keys, Settings};
use tokio_util::sync::CancellationToken;

#[tokio::main]
async fn main() -> ExitCode {
    let _telemetry = match Telemetry::start("kb", std::io::stdout) {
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
    let keys = Keys::load()?;
    let config = Arc::new(Config::load(&settings.config)?);
    let store = QdrantStore::new(config.clone(), &keys)?;
    let searcher = Arc::new(Searcher::new(store, config.clone()));

    let shutdown = CancellationToken::new();
    let options = HttpOptions {
        allowed_hosts: settings.allowed_hosts(),
        token: settings.token,
    };
    let router = router(searcher, config, options, shutdown.clone());

    let listener = tokio::net::TcpListener::bind(("0.0.0.0", settings.port)).await?;
    tracing::info!(port = settings.port, "kb is listening");
    axum::serve(
        listener,
        router.layer(hub_settings::telemetry::http_trace()),
    )
    .with_graceful_shutdown(async move {
        let _ = tokio::signal::ctrl_c().await;
        shutdown.cancel();
    })
    .await?;
    Ok(())
}
