use serde::Deserialize;
use serde_with::{DefaultOnError, serde_as};

use super::Tool;

/// What the tool posts, `{ chat_id, name, args }`: the session the model or the agent is in (the
/// Open WebUI chat, or the Agno session), and the tool with its arguments.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(from = "Posted")]
pub struct ToolRequest {
    pub chat_id: String,
    pub tool: Tool,
}

#[serde_as]
#[derive(Deserialize)]
struct Posted {
    chat_id: String,
    name: String,
    #[serde(default)]
    #[serde_as(as = "DefaultOnError")]
    args: Option<Args>,
}

/// Every argument of every tool. Each is optional here, and one that is not text is read as
/// missing, so that it is told to the model as a tool failure rather than refused as a bad
/// request.
#[serde_as]
#[derive(Default, Deserialize)]
struct Args {
    #[serde(default)]
    #[serde_as(as = "DefaultOnError")]
    text: Option<String>,
    #[serde(default)]
    #[serde_as(as = "DefaultOnError")]
    extension: Option<String>,
    #[serde(default)]
    #[serde_as(as = "DefaultOnError")]
    note: Option<String>,
    #[serde(default)]
    #[serde_as(as = "DefaultOnError")]
    team: Option<String>,
}

impl From<Posted> for ToolRequest {
    fn from(posted: Posted) -> Self {
        let Args {
            text,
            extension,
            note,
            team,
        } = posted.args.unwrap_or_default();
        let tool = match posted.name.as_str() {
            "plan" => Tool::Plan { text },
            "transfer_to_staff" => Tool::TransferToStaff {
                extension,
                note,
                team,
            },
            "end_call" => Tool::EndCall,
            _ => Tool::Unknown(posted.name),
        };
        Self {
            chat_id: posted.chat_id,
            tool,
        }
    }
}
