//! The company's `agents.yaml`: which agents Open WebUI has and what each may use.

mod agent;
mod agents_file_error;
mod effort;
mod server;
mod utils;

use std::collections::{BTreeMap, BTreeSet};
use std::path::{Path, PathBuf};

use open_webui::models::fallback_agent_id;
use serde::Deserialize;

pub use agent::Agent;
pub use agents_file_error::AgentsFileError;
pub use effort::Effort;
pub use server::Server;
pub use utils::agent_key_name;

#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct AgentsFile {
    /// The provider's model the agents are built on, unless an agent names its own. The record of
    /// each such model is hidden and granted to every group, else a user who is not an
    /// administrator gets "Model not found".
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

    /// An agent must name groups, only servers the file defines, and skill names that Open WebUI
    /// takes as an id. A base model it names must not be blank.
    fn check(&self) -> Result<(), AgentsFileError> {
        for (name, agent) in &self.agents {
            if agent
                .base_model
                .as_deref()
                .is_some_and(|id| id.trim().is_empty())
            {
                return Err(AgentsFileError::BlankBaseModel {
                    agent: name.clone(),
                });
            }
            self.check_fallback_models(name, agent)?;
            if agent.groups.is_empty() {
                return Err(AgentsFileError::NoGroups {
                    agent: name.clone(),
                });
            }
            for part in agent.skills.iter().chain(&agent.pinned) {
                if !is_skill_name(part) {
                    return Err(AgentsFileError::BadSkillName {
                        agent: name.clone(),
                        name: part.clone(),
                    });
                }
            }
            if let Some(part) = agent.pinned.iter().find(|part| agent.skills.contains(part)) {
                return Err(AgentsFileError::PinnedAndSkill {
                    agent: name.clone(),
                    name: part.clone(),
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
        self.check_agent_keys()
    }

    /// An agent that gets its own key needs an id that makes a variable name, and no two agents
    /// may make the same one, else they would share a key.
    fn check_agent_keys(&self) -> Result<(), AgentsFileError> {
        let mut seen: BTreeMap<String, &str> = BTreeMap::new();
        for (agent, names) in self.agent_header_names() {
            if !is_skill_name(agent) {
                return Err(AgentsFileError::BadAgentId {
                    agent: agent.to_owned(),
                });
            }
            for name in names {
                let key = agent_key_name(name, agent);
                if let Some(first) = seen.insert(key.clone(), agent) {
                    return Err(AgentsFileError::SameAgentKey {
                        first: first.to_owned(),
                        second: agent.to_owned(),
                        key,
                    });
                }
            }
        }
        Ok(())
    }

    /// The fallback models of an agent must each name a model other than its own, and no two may
    /// give the same copy id.
    fn check_fallback_models(&self, name: &str, agent: &Agent) -> Result<(), AgentsFileError> {
        let own = self.base_model_of(agent);
        let mut seen = BTreeSet::new();
        for model in &agent.fallback_models {
            let copy_id = fallback_agent_id(&agent.model, model);
            let agent = name.to_owned();
            let model = model.trim();
            if model.is_empty() {
                return Err(AgentsFileError::BlankFallbackModel { agent });
            }
            if model == own {
                return Err(AgentsFileError::OwnFallbackModel {
                    agent,
                    model: model.to_owned(),
                });
            }
            if !seen.insert(copy_id) {
                return Err(AgentsFileError::DuplicateFallbackModel {
                    agent,
                    model: model.to_owned(),
                });
            }
        }
        Ok(())
    }

    /// The model the agent is built on: its own `base_model`, else the file's.
    pub fn base_model_of<'a>(&'a self, agent: &'a Agent) -> &'a str {
        agent.base_model.as_deref().unwrap_or(&self.base_model)
    }

    /// Every provider model an agent is built on or falls back to, and the file's own `base_model`.
    pub fn base_models(&self) -> BTreeSet<&str> {
        std::iter::once(self.base_model.as_str())
            .chain(self.agents.values().map(|agent| self.base_model_of(agent)))
            .chain(
                self.agents
                    .values()
                    .flat_map(|agent| agent.fallback_models.iter().map(|model| model.trim())),
            )
            .collect()
    }

    /// The skills any agent lists to load on demand, each with the roles whose group reads it.
    pub fn skill_roles(&self) -> BTreeMap<&str, BTreeSet<&str>> {
        let mut skills: BTreeMap<&str, BTreeSet<&str>> = BTreeMap::new();
        for agent in self.agents.values() {
            for skill in &agent.skills {
                skills
                    .entry(skill)
                    .or_default()
                    .extend(agent.groups.iter().map(String::as_str));
            }
        }
        skills
    }

    /// The folder of the file; the company's docs are in `docs/` (else `skills/`) beside it.
    pub fn dir(&self) -> &Path {
        &self.dir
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

    /// The variables of the agents' own header values, for every server with `agent_headers` and
    /// every agent that uses it. Unlike `secret_names`, one that is not set fails only that
    /// agent's connection.
    pub fn agent_secret_names(&self) -> BTreeSet<String> {
        self.agent_keys(None)
            .into_iter()
            .map(|(_, key)| key)
            .collect()
    }

    /// Each agent that uses a server whose `agent_headers` names `name` (any name when `None`),
    /// with the variable of its own value.
    pub fn agent_keys(&self, name: Option<&str>) -> BTreeSet<(&str, String)> {
        self.agent_header_names()
            .flat_map(|(agent, names)| {
                names
                    .filter(move |own| name.is_none_or(|name| name == *own))
                    .map(move |own| (agent, agent_key_name(own, agent)))
            })
            .collect()
    }

    /// Each agent that uses a server with `agent_headers`, with the names those headers give.
    fn agent_header_names(
        &self,
    ) -> impl Iterator<Item = (&str, impl Iterator<Item = &str> + Clone)> {
        self.agents.iter().filter_map(|(agent, spec)| {
            let names = spec
                .tools
                .keys()
                .filter_map(|server| self.servers.get(server))
                .flat_map(|server| server.agent_headers.values().map(String::as_str));
            (names.clone().next().is_some()).then_some((agent.as_str(), names))
        })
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

/// Open WebUI takes a skill's id in lower case, with digits, `-` and `_`.
pub(crate) fn is_skill_name(name: &str) -> bool {
    !name.is_empty()
        && name
            .chars()
            .all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == '-' || c == '_')
}

#[cfg(test)]
mod tests;
