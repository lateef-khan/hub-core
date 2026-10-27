use std::process::ExitCode;

use clap::Parser;
use hub_agents::cli::Cli;
use hub_agents::crypto_provider;

#[tokio::main]
async fn main() -> ExitCode {
    crypto_provider::install();
    Cli::parse().run().await
}
