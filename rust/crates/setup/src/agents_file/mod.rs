//! The company's `agents.yaml`: which agents Open WebUI has and what each may use.

mod agent;
mod agents_file_error;
mod server;

use std::collections::{BTreeMap, BTreeSet};
use std::path::{Path, PathBuf};

use serde::Deserialize;

pub use agent::Agent;
pub use agents_file_error::AgentsFileError;
pub use server::Server;

#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct AgentsFile {
    /// The provider's model every agent is built on. Its record is hidden and granted to every
    /// group, else a user who is not an administrator gets "Model not found".
    pub base_model: String,
    /// The MCP servers the agents may use, by a short id.
    #[serde(default)]
    pub servers: BTreeMap<String, Server>,
    /// Local accounts the other programs sign in as. Each gets an API key.
    #[serde(default)]
    pub service_accounts: Vec<String>,
    /// The model Open WebUI runs its small jobs on (titles, tags, follow-ups). Blank leaves
    /// Open WebUI's choice, which is the model of the chat. A small, cheap model is enough.
    #[serde(default)]
    pub task_model: Option<String>,
    pub agents: BTreeMap<String, Agent>,
    /// The folder of the file; prompt files are named relative to it.
    #[serde(skip)]
    dir: PathBuf,
}

impl AgentsFile {
    pub fn load(path: &Path) -> Result<Self, AgentsFileError> {
        let text = std::fs::read_to_string(path).map_err(|source| AgentsFileError::Read {
            path: path.to_owned(),
            source,
        })?;
        let mut file = Self::parse(&text).map_err(|source| AgentsFileError::Parse {
            path: path.to_owned(),
            source,
        })?;
        file.dir = path.parent().unwrap_or(Path::new("")).to_owned();
        file.check()?;
        Ok(file)
    }

    fn parse(text: &str) -> Result<Self, serde_norway::Error> {
        serde_norway::from_str(text)
    }

    /// An agent must name groups, and only servers the file defines.
    fn check(&self) -> Result<(), AgentsFileError> {
        for (name, agent) in &self.agents {
            if agent.groups.is_empty() {
                return Err(AgentsFileError::NoGroups {
                    agent: name.clone(),
                });
            }
            if let Some(server) = agent
                .tools
                .keys()
                .find(|server| !self.servers.contains_key(*server))
            {
                return Err(AgentsFileError::UnknownServer {
                    agent: name.clone(),
                    server: server.clone(),
                });
            }
        }
        Ok(())
    }

    /// The roles: one Open WebUI group each, named like the role.
    pub fn roles(&self) -> BTreeSet<&str> {
        self.agents
            .values()
            .flat_map(|agent| agent.groups.iter().map(String::as_str))
            .collect()
    }

    /// The names of the secrets the servers' headers read from the environment.
    pub fn secret_names(&self) -> BTreeSet<&str> {
        self.servers
            .values()
            .flat_map(|server| server.headers.values().map(String::as_str))
            .collect()
    }

    /// The ids of the Python tools any agent names.
    pub fn python_tool_ids(&self) -> BTreeSet<&str> {
        self.agents
            .values()
            .flat_map(|agent| agent.python_tools.iter().map(String::as_str))
            .collect()
    }

    /// The text of an agent's prompt file.
    pub fn prompt(&self, agent: &Agent) -> Result<String, AgentsFileError> {
        let path = self.dir.join(&agent.prompt);
        std::fs::read_to_string(&path).map_err(|source| AgentsFileError::Read { path, source })
    }
}

#[cfg(test)]
mod tests;
