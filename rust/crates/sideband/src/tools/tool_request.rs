use serde::Deserialize;
use serde_with::{DefaultOnError, serde_as};

use super::Tool;

/// What the Open WebUI tool posts, `{ chat_id, name, args }`: the chat the model is in, and the
/// tool with its arguments.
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
    department: Option<String>,
    #[serde(default)]
    #[serde_as(as = "DefaultOnError")]
    summary: Option<String>,
}

impl From<Posted> for ToolRequest {
    fn from(posted: Posted) -> Self {
        let Args {
            text,
            department,
            summary,
        } = posted.args.unwrap_or_default();
        let tool = match posted.name.as_str() {
            "business_hours" => Tool::BusinessHours,
            "plan" => Tool::Plan { text },
            "transfer_to_staff" => Tool::TransferToStaff {
                department,
                summary,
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
