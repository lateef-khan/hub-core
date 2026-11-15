//! The tools the Open WebUI model calls through `POST /tool`.

mod field_row;
mod field_text;
mod human_request;
mod known_tool;
mod lenient;
mod request_human;
mod request_human_args;
mod team_row;
mod tool;
mod tool_answer;
mod tool_error;
mod tool_request;
mod tool_result;
mod utils;

use std::sync::Arc;

use axum::Json;
use axum::extract::State;
use chatwoot::models::CustomAttributeModel;

use crate::app::App;
use crate::assistant::Assistant;
use crate::conversation::TITLE_PREFIX;

use human_request::HumanRequest;
use known_tool::KnownTool;
use tool::Tool;
use tool_answer::ToolAnswer;
use tool_error::ToolError;
use tool_request::ToolRequest;
use tool_result::ToolResult;

/// What the model is told when a tool cannot run, so it does not promise what did not happen.
const FAILED: &str = "The tool failed.";
const NO_OFFICE_HOURS: &str =
    "Office hours are not set here. Use the clock tool to find out whether a team is open.";

pub(crate) async fn call<A: Assistant>(
    State(app): State<Arc<App<A>>>,
    Json(request): Json<ToolRequest>,
) -> Json<ToolAnswer> {
    let result = app.run_tool(&request).await.unwrap_or_else(|error| {
        tracing::error!(tool = request.tool.name(), %error, "tool failed");
        ToolResult::Text(FAILED.to_owned())
    });
    Json(ToolAnswer { result })
}

impl<A: Assistant> App<A> {
    async fn run_tool(&self, request: &ToolRequest) -> Result<ToolResult, ToolError> {
        let conversation = self.conversation_of(&request.chat_id).await?;
        tracing::info!(conversation, tool = request.tool.name(), "tool");
        Ok(match &request.tool {
            Tool::Known(KnownTool::ListTeams) => self.list_teams().await?,
            Tool::Known(KnownTool::ListContactFields) => self.list_contact_fields().await?,
            Tool::Known(KnownTool::BusinessHours) => match self.office_hours().await? {
                Some(hours) => ToolResult::Hours(hours),
                None => ToolResult::Text(NO_OFFICE_HOURS.to_owned()),
            },
            Tool::Known(KnownTool::RequestHuman { args }) => {
                ToolResult::Text(self.request_human(conversation, args.clone()).await?)
            }
            Tool::Unknown { name } => ToolResult::Text(format!("Unknown tool {name}.")),
        })
    }

    /// The Chatwoot conversation a chat belongs to, from the chat's title.
    async fn conversation_of(&self, chat_id: &str) -> Result<u64, ToolError> {
        let title = self.assistant.title_of(chat_id).await?;
        title
            .strip_prefix(TITLE_PREFIX)
            .and_then(|id| id.parse().ok())
            .ok_or(ToolError::NotAWebChat)
    }

    async fn list_teams(&self) -> Result<ToolResult, ToolError> {
        let teams = self.staff.teams().list().await?;
        Ok(ToolResult::Teams(
            teams.into_iter().map(Into::into).collect(),
        ))
    }

    async fn list_contact_fields(&self) -> Result<ToolResult, ToolError> {
        let definitions = self
            .staff
            .custom_attribute_definitions()
            .list(CustomAttributeModel::Contact)
            .await?;
        Ok(ToolResult::Fields(
            definitions.into_iter().map(Into::into).collect(),
        ))
    }
}
