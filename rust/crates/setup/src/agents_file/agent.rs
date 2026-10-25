use std::collections::BTreeMap;
use std::path::PathBuf;

use serde::Deserialize;

/// One Open WebUI model: the prompt, who may use it, and which tools it has.
#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Agent {
    /// The model's id in Open WebUI.
    pub model: String,
    /// The name people see.
    pub name: String,
    /// The system prompt file, relative to the folder of `agents.yaml`.
    pub prompt: PathBuf,
    /// The roles whose group may use the model.
    pub groups: Vec<String>,
    /// For each MCP server, the names of the tools this agent may call.
    #[serde(default)]
    pub tools: BTreeMap<String, Vec<String>>,
    /// Ids of Python tools: the file names, without `.py`, in Hub Core's or the company's folder.
    #[serde(default)]
    pub python_tools: Vec<String>,
    /// The chat length, in tokens, at which Open WebUI summarizes the chat. Open WebUI's own
    /// limit is 80000 whatever the model can hold, so set it below the smallest window an agent's
    /// model has. Blank leaves Open WebUI's limit.
    #[serde(default)]
    pub compact_token_threshold: Option<u64>,
    /// Gives the agent the Hub terminal (Open Terminal), where it makes Excel files and charts with
    /// Python. Only the groups of the agents that have it may use the terminal.
    #[serde(default)]
    pub terminal: bool,
}
