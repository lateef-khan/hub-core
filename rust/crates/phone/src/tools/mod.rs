//! The phone tools of the model, which an Open WebUI tool posts here as
//! `{ chat_id, name, args }`. This door is for the private network only.

mod tool;
mod tool_answer;
mod tool_error;
mod tool_request;

use std::sync::Arc;

use axum::extract::State;
use axum::routing::post;
use axum::{Json, Router};

use crate::app::App;
use crate::assistant::Assistant;
use crate::call::{Call, TITLE_PREFIX};
use crate::live::AppendKind;

pub use tool::Tool;
pub use tool_answer::ToolAnswer;
pub use tool_error::ToolError;

const CALL_AGAIN: &str = "A person cannot be put on this call. Tell the caller you cannot connect them now, and ask them to call again in office hours.";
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
                let text = text
                    .as_deref()
                    .ok_or(ToolError::MissingArgument("the plan text"))?;
                Ok(plan(&call, text))
            }
            Tool::BusinessHours => Ok(serde_json::to_string(&self.office_hours().await?)?),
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
            return Ok(format!(
                "The office is closed now; it opens {}. Tell the caller, and ask them to call again then.",
                hours
                    .next_opening
                    .as_deref()
                    .unwrap_or("on the next working day")
            ));
        }
        Ok(call
            .request_transfer(&line, summary.unwrap_or_default())
            .to_owned())
    }
}

/// The plan goes to the voice as a note it alone sees; the newest plan replaces the others.
fn plan(call: &Call, text: &str) -> String {
    let number = {
        let mut state = call.state();
        state.plans += 1;
        state.plans
    };
    call.out.append(
        AppendKind::Thinking,
        None,
        &format!("Plan {number}. This replaces every earlier plan.\n{text}"),
    );
    "The plan is sent to the voice.".to_owned()
}
