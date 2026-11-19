use hub_settings::telemetry::Telemetry;
use secrecy::{ExposeSecret, SecretString};
use std::collections::BTreeMap;
use std::process::ExitCode;

use open_webui::OpenWebUiClient;

use crate::agents_file::AgentsFile;
use crate::apply::Apply;
use crate::logo::Logo;
use crate::python_files::PythonFiles;
use crate::settings::Settings;
use crate::skill_files::SkillFiles;

/// The `setup` command: makes Open WebUI match the company's `agents.yaml`.
#[derive(Debug)]
pub struct SetupCommand;

impl SetupCommand {
    /// Runs the setup and says how it went. Call it inside the async runtime.
    pub async fn run() -> ExitCode {
        // Standard output holds only the `KEY=value` lines the caller writes into the secrets file.
        let _telemetry = match Telemetry::start("setup", std::io::stderr) {
            Ok(telemetry) => telemetry,
            Err(error) => {
                eprintln!("{error}");
                return ExitCode::FAILURE;
            }
        };
        match run().await {
            Ok(true) => ExitCode::SUCCESS,
            Ok(false) => ExitCode::FAILURE,
            Err(error) => {
                tracing::error!("{error}");
                ExitCode::FAILURE
            }
        }
    }
}

/// `true` when every item was applied.
async fn run() -> Result<bool, Box<dyn std::error::Error>> {
    let settings = Settings::load()?;
    let file = AgentsFile::load(&settings.agents)?;
    let python = PythonFiles::load(
        &settings.hub_dir,
        settings.company_tools(),
        settings.company_filters(),
    )?;
    let skills = SkillFiles::load(&settings.hub_dir, &SkillFiles::company_dir(file.dir()))?;
    let logo = settings.logo().map(|path| Logo::load(path)).transpose()?;

    let mut secrets = BTreeMap::new();
    for name in file.secret_names() {
        let value = std::env::var(name).map_err(|_| format!("{name} is not set"))?;
        secrets.insert(name.to_owned(), SecretString::from(value));
    }
    // The passwords the last run made, so this run does not set new ones. An agent's own header
    // value that is not set fails only that agent's connection.
    let passwords = file
        .service_accounts
        .iter()
        .map(|account| crate::apply::password_name(account));
    for name in passwords.chain(file.agent_secret_names()) {
        if let Some(value) = std::env::var(&name)
            .ok()
            .filter(|value| !value.trim().is_empty())
        {
            secrets.insert(name, SecretString::from(value));
        }
    }

    let terminal = settings.terminal();
    let client = OpenWebUiClient::new(settings.url, settings.token);
    let report = Apply::new(
        &client,
        &file,
        &python,
        &skills,
        logo.as_ref(),
        terminal.as_ref(),
        &secrets,
    )
    .run()
    .await;

    for (name, key) in &report.keys {
        println!("{name}={}", key.expose_secret());
    }
    if !report.failures.is_empty() {
        tracing::error!("{} item(s) could not be applied", report.failures.len());
    }
    Ok(report.failures.is_empty())
}
