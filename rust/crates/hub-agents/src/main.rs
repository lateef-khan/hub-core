use std::process::ExitCode;

use clap::Parser;
use hub_agents::cli::Cli;

#[tokio::main]
async fn main() -> ExitCode {
    Cli::parse().run().await
}
