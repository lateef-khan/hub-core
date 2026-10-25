use hub_settings::telemetry::Telemetry;
use secrecy::{ExposeSecret, SecretString};
use std::collections::BTreeMap;
use std::process::ExitCode;

use open_webui::OpenWebUiClient;
use setup::agents_file::AgentsFile;
use setup::apply::Apply;
use setup::logo::Logo;
use setup::python_files::PythonFiles;
use setup::settings::Settings;

#[tokio::main]
async fn main() -> ExitCode {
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

/// `true` when every item was applied.
async fn run() -> Result<bool, Box<dyn std::error::Error>> {
    let settings = Settings::load()?;
    let file = AgentsFile::load(&settings.agents)?;
    let python = PythonFiles::load(&settings.hub_dir, settings.company_tools())?;
    let logo = settings.logo().map(|path| Logo::load(path)).transpose()?;

    let mut secrets = BTreeMap::new();
    for name in file.secret_names() {
        let value = std::env::var(name).map_err(|_| format!("{name} is not set"))?;
        secrets.insert(name.to_owned(), SecretString::from(value));
    }

    let client = OpenWebUiClient::new(settings.url, settings.token);
    let report = Apply::new(&client, &file, &python, logo.as_ref(), &secrets)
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
