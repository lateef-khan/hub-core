//! The phone tools of the model, which an Open WebUI tool posts here as
//! `{ chat_id, name, args }`. This door is for the private network only.

mod tool_error;
mod tool_request;

use std::sync::Arc;

use axum::extract::State;
use axum::routing::post;
use axum::{Json, Router};
use serde_json::{Value, json};

use crate::app::App;
use crate::assistant::Assistant;
use crate::call::Call;
use crate::live::AppendKind;

pub use tool_error::ToolError;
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
) -> Json<Value> {
    let result = match app.run_tool(&request).await {
        Ok(result) => result,
        Err(error) => format!("The tool failed: {error}"),
    };
    Json(json!({ "result": result }))
}

impl<A: Assistant> App<A> {
    async fn run_tool(&self, request: &ToolRequest) -> Result<String, ToolError> {
        let call = self.call_of_chat(&request.chat_id).await?;
        match request.name.as_str() {
            "plan" => {
                let text = request.args["text"]
                    .as_str()
                    .ok_or(ToolError::MissingArgument("the plan text"))?;
                Ok(plan(&call, text))
            }
            "business_hours" => Ok(serde_json::to_string(&self.office_hours().await?)?),
            other => Ok(format!("Unknown tool {other}.")),
        }
    }

    /// The call whose chat this is. The chat is titled `call:<key>`.
    async fn call_of_chat(&self, chat_id: &str) -> Result<Arc<Call>, ToolError> {
        let title = self.assistant.title_of(chat_id).await?;
        let key = title.strip_prefix("call:").ok_or(ToolError::NotACall)?;
        self.calls
            .lock()
            .await
            .get(key)
            .cloned()
            .ok_or(ToolError::CallEnded)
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
