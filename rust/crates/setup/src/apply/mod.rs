//! Makes Open WebUI match the file, one kind of item at a time. An item that fails is logged and
//! skipped, and the rest goes on.

mod agent_models;
mod base_model;
mod connections;
mod defaults;
mod fallback_copies;
mod filters;
mod groups;
mod python_tools;
mod refresh;
mod report;
mod service_accounts;
mod skills;
mod terminal;
mod utils;

use secrecy::SecretString;
use std::collections::BTreeMap;

use open_webui::OpenWebUiClient;

use crate::agents_file::AgentsFile;
use crate::logo::Logo;
use crate::python_files::PythonFiles;
use crate::skill_files::SkillFiles;
use crate::terminal::Terminal;

pub use report::Report;
pub(crate) use service_accounts::password_name;

#[derive(Debug)]
pub struct Apply<'a> {
    client: &'a OpenWebUiClient,
    file: &'a AgentsFile,
    python: &'a PythonFiles,
    /// The skills and pinned parts.
    skill_files: &'a SkillFiles,
    /// The picture of every agent; none leaves Open WebUI's own.
    logo: Option<&'a Logo>,
    /// How Open WebUI reaches the Hub terminal; none when its key is not set.
    terminal: Option<&'a Terminal>,
    /// The values of the secrets the servers' headers name.
    secrets: &'a BTreeMap<String, SecretString>,
}

impl<'a> Apply<'a> {
    pub fn new(
        client: &'a OpenWebUiClient,
        file: &'a AgentsFile,
        python: &'a PythonFiles,
        skill_files: &'a SkillFiles,
        logo: Option<&'a Logo>,
        terminal: Option<&'a Terminal>,
        secrets: &'a BTreeMap<String, SecretString>,
    ) -> Self {
        Self {
            client,
            file,
            python,
            skill_files,
            logo,
            terminal,
            secrets,
        }
    }

    pub async fn run(&self) -> Report {
        let mut report = Report::default();
        service_accounts::apply(self, &mut report).await;
        defaults::apply(self, &mut report).await;
        let groups = groups::apply(self, &mut report).await;
        base_model::apply(self, &groups, &mut report).await;
        connections::apply(self, &groups, &mut report).await;
        python_tools::apply(self, &groups, &mut report).await;
        skills::apply(self, &groups, &mut report).await;
        filters::apply(self, &mut report).await;
        let terminal = terminal::apply(self, &groups, &mut report).await;
        agent_models::apply(self, &groups, terminal, &mut report).await;
        // Open WebUI caches the model list and the inlet filters read the cache, so this is last.
        refresh::apply(self, &mut report).await;
        report
    }
}
