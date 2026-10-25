//! `hub-agents health`: asks a running `serve` on this machine how it is. The image has no curl,
//! so the container's health check needs the program itself.

use std::process::ExitCode;
use std::time::Duration;

use crate::settings::HubSettings;

#[derive(Debug)]
pub struct HealthCommand;

impl HealthCommand {
    /// Exits with success when `/health` answers 200, whatever the features say.
    pub async fn run() -> ExitCode {
        let settings = match HubSettings::load() {
            Ok(settings) => settings,
            Err(error) => {
                eprintln!("{error}");
                return ExitCode::FAILURE;
            }
        };
        match Self::check(settings.private_port).await {
            Ok(()) => ExitCode::SUCCESS,
            Err(error) => {
                eprintln!("{error}");
                ExitCode::FAILURE
            }
        }
    }

    pub async fn check(private_port: u16) -> Result<(), reqwest::Error> {
        reqwest::Client::builder()
            .timeout(Duration::from_secs(5))
            .build()?
            .get(format!("http://127.0.0.1:{private_port}/health"))
            .send()
            .await?
            .error_for_status()
            .map(drop)
    }
}

#[cfg(test)]
mod tests;
