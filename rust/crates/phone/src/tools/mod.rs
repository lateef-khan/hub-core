//! The phone tools of the model, which an Open WebUI tool posts here as
//! `{ chat_id, name, args }`. This door is for the private network only.

mod tool;
mod tool_answer;
mod tool_error;
mod tool_request;
mod utils;

use std::sync::Arc;

use axum::extract::State;
use axum::routing::post;
use axum::{Json, Router};

use crate::app::App;
use crate::assistant::Assistant;
use crate::call::{Call, TITLE_PREFIX};

pub use tool::Tool;
pub use tool_answer::ToolAnswer;
pub use tool_error::ToolError;
use utils::opening_words::opening_words;
pub(crate) use utils::plan_text::PLAN_LIMIT;
use utils::plan_text::plan_text;

const CALL_AGAIN: &str = "A person cannot be put on this call. Tell the caller you cannot connect them now, and ask them to try again later.";
pub use tool_request::ToolRequest;

/// `POST /tool`.
pub fn router<A: Assistant>(app: Arc<App<A>>) -> Router {
    Router::new()
        .route("/tool", post(call::<A>))
        .with_state(app)
}

async fn call<A: Assistant>(
    State(app): State<Arc<App<A>>>,
    Json(request): Json<ToolRequest>,
) -> Json<ToolAnswer> {
    let result = match app.run_tool(&request).await {
        Ok(result) => result,
        Err(error) => format!("The tool failed: {error}"),
    };
    Json(ToolAnswer { result })
}

impl<A: Assistant> App<A> {
    async fn run_tool(&self, request: &ToolRequest) -> Result<String, ToolError> {
        let call = self.call_of_chat(&request.chat_id).await?;
        match &request.tool {
            Tool::Plan { text } => {
                call.plan(plan_text(text.as_deref())?);
                Ok("The plan is sent to the voice.".to_owned())
            }
            Tool::BusinessHours => {
                let mut hours = self.office_hours().await?;

                if hours.opens_in_minutes.is_some() {
                    hours.next_opening = Some(opening_words(&hours));
                }
                Ok(serde_json::to_string(&hours)?)
            }
            Tool::TransferToStaff {
                department,
                summary,
            } => {
                self.transfer_to_staff(&call, department.as_deref(), summary.as_deref())
                    .await
            }
            Tool::EndCall => Ok(call.request_end().to_owned()),
            Tool::Unknown(other) => Ok(format!("Unknown tool {other}.")),
        }
    }

    /// The call whose chat this is. The chat is titled `call:<key>`.
    async fn call_of_chat(&self, chat_id: &str) -> Result<Arc<Call>, ToolError> {
        let title = self.assistant.title_of(chat_id).await?;
        let key = title
            .strip_prefix(TITLE_PREFIX)
            .ok_or(ToolError::NotACall)?;
        self.calls
            .lock()
            .await
            .get(key)
            .cloned()
            .ok_or(ToolError::CallEnded)
    }
}

impl<A: Assistant> App<A> {
    /// Puts the call through to a department, unless nobody is there to answer.
    async fn transfer_to_staff(
        &self,
        call: &Call,
        department: Option<&str>,
        summary: Option<&str>,
    ) -> Result<String, ToolError> {
        let Some(line) = self.options.phone.transfer_line(department) else {
            return Ok(CALL_AGAIN.to_owned());
        };
        // Nobody answers a transferred call while the office is closed, and a call that rings
        // out is a failed transfer.
        let hours = self.office_hours().await?;
        if !hours.open {
            tracing::info!(
                call = call.key,
                department = line.department,
                "transfer refused: the office is closed"
            );
            // Staff find the case when the office opens. The caller is still promised no call back.
            call.note_not_put_through(&line, summary.unwrap_or_default())
                .await;
            return Ok(format!(
                "The office is closed now; it opens {}. Tell the caller, and ask them to call again then.",
                opening_words(&hours)
            ));
        }
        Ok(call
            .request_transfer(&line, summary.unwrap_or_default())
            .await
            .to_owned())
    }
}
