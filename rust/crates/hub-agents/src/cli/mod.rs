//! The command line: `serve`, `setup`, `agent-keys` and `health`.

mod command;

use std::process::ExitCode;

use clap::Parser;
use hub_host::{HostContext, Shutdown};
use hub_settings::telemetry::Telemetry;
use setup::{AgentKeysCommand, SetupCommand};
use tokio::net::TcpListener;

use crate::health_command::HealthCommand;
use crate::hub::Hub;
use crate::serve::Serve;
use crate::settings::HubSettings;

pub use command::Command;

#[derive(Debug, Parser)]
#[command(name = "hub-agents", version, about)]
pub struct Cli {
    #[command(subcommand)]
    pub command: Command,
}

impl Cli {
    pub async fn run(self) -> ExitCode {
        match self.command {
            Command::Serve => serve().await,
            Command::Setup => SetupCommand::run().await,
            Command::AgentKeys { name } => AgentKeysCommand::run(name.as_deref()),
            Command::Health => HealthCommand::run().await,
        }
    }
}

async fn serve() -> ExitCode {
    let _telemetry = match Telemetry::start("hub-agents", std::io::stdout) {
        Ok(telemetry) => telemetry,
        Err(error) => {
            eprintln!("{error}");
            return ExitCode::FAILURE;
        }
    };
    // A panic goes to the log and the traces, with the span of the feature that panicked.
    std::panic::set_hook(Box::new(tracing_panic::panic_hook));
    match try_serve().await {
        Ok(()) => ExitCode::SUCCESS,
        Err(error) => {
            tracing::error!("{error}");
            ExitCode::FAILURE
        }
    }
}

async fn try_serve() -> Result<(), Box<dyn std::error::Error>> {
    let settings = HubSettings::load()?;
    let ctx = HostContext::default();
    Shutdown::on_signal(ctx.shutdown.clone())?;
    let public = TcpListener::bind(("0.0.0.0", settings.public_port)).await?;
    let private = TcpListener::bind(("0.0.0.0", settings.private_port)).await?;
    tracing::info!(
        public_port = settings.public_port,
        private_port = settings.private_port,
        "the hub is listening"
    );
    let hub = Hub::start(&settings, &ctx);
    Serve::new(ctx, settings.drain(), public, private)
        .run(hub)
        .await?;
    Ok(())
}
