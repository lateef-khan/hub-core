use serde::Deserialize;

use super::Tool;

/// What the Open WebUI tool posts, `{ chat_id, name, args }`: the chat the model is in, and the
/// tool with its arguments.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(from = "Posted")]
pub struct ToolRequest {
    pub chat_id: String,
    pub tool: Tool,
}

#[derive(Deserialize)]
struct Posted {
    chat_id: String,
    name: String,
    #[serde(default)]
    args: Option<Args>,
}

/// Every argument of every tool. Each is optional here, so that a missing one is told to the
/// model as a tool failure rather than refused as a bad request.
#[derive(Default, Deserialize)]
struct Args {
    text: Option<String>,
    department: Option<String>,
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
