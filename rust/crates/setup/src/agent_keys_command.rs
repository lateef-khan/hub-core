use std::path::PathBuf;
use std::process::ExitCode;

use serde::Deserialize;

use crate::agents_file::AgentsFile;

/// The `agent-keys` command: one line `<agent> <variable>` for each agent that sends its own
/// value of an `agent_headers` header named `name`, or of any such header without a name. It reads only `agents.yaml` and changes
/// nothing, so the ERP's setup can make a user for each agent before Open WebUI is up.
#[derive(Debug)]
pub struct AgentKeysCommand;

/// Only the file's path: this command needs no Open WebUI address or key.
#[derive(Debug, Deserialize)]
struct AgentsPath {
    agents: PathBuf,
}

impl AgentKeysCommand {
    pub fn run(name: Option<&str>) -> ExitCode {
        match lines(name) {
            Ok(lines) => {
                for line in lines {
                    println!("{line}");
                }

                ExitCode::SUCCESS
            }
            Err(error) => {
                eprintln!("{error}");
                ExitCode::FAILURE
            }
        }
    }
}

fn lines(name: Option<&str>) -> Result<Vec<String>, Box<dyn std::error::Error>> {
    let path: AgentsPath = hub_settings::load("OPENWEBUI_SETUP_")?;
    let file = AgentsFile::load(&path.agents)?;

    Ok(file
        .agent_keys(name)
        .into_iter()
        .map(|(agent, key)| format!("{agent} {key}"))
        .collect())
}
