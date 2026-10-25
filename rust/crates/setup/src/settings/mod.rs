//! The program's settings, read from the environment as `OPENWEBUI_SETUP_*`.

use secrecy::SecretString;
use std::path::PathBuf;

use hub_settings::SettingsError;
use serde::Deserialize;
use url::Url;

#[derive(Debug, Clone, Deserialize)]
pub struct Settings {
    /// Open WebUI's address.
    pub url: Url,
    /// The API key or sign-in token of an Open WebUI administrator.
    pub token: SecretString,
    /// The company's `agents.yaml`. Prompt files are named relative to its folder.
    pub agents: PathBuf,
    /// Hub Core's Open WebUI files: `tools/*.py` and `filters/*.py` are read from it.
    pub hub_dir: PathBuf,
    /// The company's own Python tools, `*.py`. Blank means there are none.
    #[serde(default)]
    company_tools: Option<PathBuf>,
    /// The brand logo, which becomes the picture of every agent. Blank means no picture.
    #[serde(default)]
    logo: Option<PathBuf>,
}

impl Settings {
    pub fn load() -> Result<Self, SettingsError> {
        hub_settings::load("OPENWEBUI_SETUP_")
    }

    pub fn logo(&self) -> Option<&PathBuf> {
        self.logo
            .as_ref()
            .filter(|path| !path.as_os_str().is_empty())
    }

    pub fn company_tools(&self) -> Option<&PathBuf> {
        self.company_tools
            .as_ref()
            .filter(|path| !path.as_os_str().is_empty())
    }
}

#[cfg(test)]
mod tests;
