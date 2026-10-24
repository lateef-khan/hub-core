//! The tools the Open WebUI model calls through `POST /tool`.

mod human_request;
mod request_human;
mod tool_error;
mod tool_request;
mod utils;

use std::sync::Arc;

use axum::Json;
use axum::extract::State;
use chatwoot::models::CustomAttributeModel;
use serde_json::{Value, json};

use crate::app::App;
use crate::assistant::Assistant;
use crate::conversation::TITLE_PREFIX;

use human_request::HumanRequest;
use tool_error::ToolError;
use tool_request::ToolRequest;

/// What the model is told when a tool cannot run, so it does not promise what did not happen.
const FAILED: &str = "The tool failed.";

pub(crate) async fn call<A: Assistant>(
    State(app): State<Arc<App<A>>>,
    Json(request): Json<ToolRequest>,
) -> Json<Value> {
    let result = app.run_tool(&request).await.unwrap_or_else(|error| {
        tracing::error!(tool = request.name, %error, "tool failed");
        json!(FAILED)
    });
    Json(json!({ "result": result }))
}

impl<A: Assistant> App<A> {
    async fn run_tool(&self, request: &ToolRequest) -> Result<Value, ToolError> {
        let conversation = self.conversation_of(&request.chat_id).await?;
        tracing::info!(conversation, tool = request.name, "tool");
        match request.name.as_str() {
            "list_teams" => self.list_teams().await,
            "list_contact_fields" => self.list_contact_fields().await,
            "business_hours" => Ok(serde_json::to_value(self.office_hours().await?)?),
            "request_human" => {
                let human = HumanRequest::from_args(&request.args);
                Ok(json!(self.request_human(conversation, human).await?))
            }
            other => Ok(json!(format!("Unknown tool {other}."))),
        }
    }

    /// The Chatwoot conversation a chat belongs to, from the chat's title.
    async fn conversation_of(&self, chat_id: &str) -> Result<u64, ToolError> {
        let title = self.assistant.title_of(chat_id).await?;
        title
            .strip_prefix(TITLE_PREFIX)
            .and_then(|id| id.parse().ok())
            .ok_or(ToolError::NotAWebChat)
    }

    async fn list_teams(&self) -> Result<Value, ToolError> {
        let teams = self.staff.teams().list().await?;
        Ok(Value::Array(
            teams
                .into_iter()
                .map(|team| {
                    json!({ "id": team.id, "name": team.name, "description": team.description })
                })
                .collect(),
        ))
    }

    async fn list_contact_fields(&self) -> Result<Value, ToolError> {
        let definitions = self
            .staff
            .custom_attribute_definitions()
            .list(CustomAttributeModel::Contact)
            .await?;
        Ok(Value::Array(
            definitions
                .into_iter()
                .map(|definition| {
                    json!({
                        "key": definition.attribute_key,
                        "type": definition.attribute_display_type,
                        "description": definition.attribute_description,
                    })
                })
                .collect(),
        ))
    }
}
