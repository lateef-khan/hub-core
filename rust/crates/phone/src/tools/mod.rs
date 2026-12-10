//! The phone tools of the model or the agent, which an Open WebUI tool or an Agno agent's tool
//! posts here as `{ chat_id, name, args }`. This door is for the private network only.

mod tool;
mod tool_answer;
mod tool_error;
mod tool_request;
mod utils;

use std::sync::Arc;

use axum::extract::State;
use axum::routing::post;
use axum::{Json, Router};
use staff_note::StaffNote;

use crate::app::App;
use crate::assistant::Assistant;
use crate::call::{Call, TITLE_PREFIX};
use crate::phone_file::{TransferMode, TransferRefusal};

pub use tool::Tool;
pub use tool_answer::ToolAnswer;
pub use tool_error::ToolError;
pub(crate) use utils::plan_text::PLAN_LIMIT;
use utils::plan_text::plan_text;

const NOT_AN_EXTENSION: &str = "That is not an extension you may put a caller through to. Give the extension exactly as your documents write it. Do not give an outside number.";
const NO_NOTE: &str = "Nobody is put through: the private note is missing. Write the private note for staff as your documents' template says, then call transfer_to_staff again with it.";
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
        let call = self.call_of_session(&request.chat_id).await?;
        match &request.tool {
            Tool::Plan { text } => {
                call.plan(plan_text(text.as_deref())?);
                Ok("The plan is sent to the voice.".to_owned())
            }
            Tool::TransferToStaff {
                extension,
                note,
                team,
            } => {
                self.transfer_to_staff(
                    &call,
                    extension.as_deref(),
                    note.as_deref(),
                    team.as_deref(),
                )
                .await
            }
            Tool::EndCall => Ok(call.request_end().to_owned()),
            Tool::Unknown(other) => Ok(format!("Unknown tool {other}.")),
        }
    }

    /// The call whose session this is. The session is titled `call:<key>`.
    async fn call_of_session(&self, session_id: &str) -> Result<Arc<Call>, ToolError> {
        let title = self.assistant.title_of(session_id).await?;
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
    /// Puts the call through to the extension the model gave, when the phone file allows it and,
    /// in mode `goto`, GoTo has it. The model does not know whether anyone is there: it checked
    /// the clock before it asked.
    async fn transfer_to_staff(
        &self,
        call: &Call,
        extension: Option<&str>,
        note: Option<&str>,
        team: Option<&str>,
    ) -> Result<String, ToolError> {
        let asked = extension.unwrap_or_default().trim();

        let line = match self.options.phone.transfer_line(asked) {
            Ok(line) => line,
            Err(TransferRefusal::NotAllowed) => {
                tracing::warn!(
                    call = call.key,
                    "transfer refused: not an allowed extension"
                );
                return Ok(NOT_AN_EXTENSION.to_owned());
            }
            Err(TransferRefusal::NoLine) => return Ok(CALL_AGAIN.to_owned()),
        };

        let Ok(note) = StaffNote::new(note.unwrap_or_default()) else {
            tracing::warn!(call = call.key, "transfer refused: the note is missing");
            return Ok(NO_NOTE.to_owned());
        };

        if let (TransferMode::Goto, Some(system)) =
            (self.options.phone.transfer.mode, &self.phone_system)
            && !system
                .has_extension(asked)
                .await
                .map_err(ToolError::PhoneSystem)?
        {
            tracing::warn!(
                call = call.key,
                extension = asked,
                "transfer refused: the phone system has no such extension"
            );
            return Ok(format!(
                "The phone system has no extension {asked}. Check the extension in your documents and give it exactly as they write it. Do not guess one."
            ));
        }

        Ok(call
            .request_transfer(&line, note.text(), team)
            .await
            .to_owned())
    }
}
