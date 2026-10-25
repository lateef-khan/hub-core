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
}
