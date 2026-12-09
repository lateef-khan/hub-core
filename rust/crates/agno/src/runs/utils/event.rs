use serde_json::Value;

use crate::runs::Kind;
use crate::runs::event_data::EventData;
use crate::runs::run_event::RunEvent;
use crate::runs::step_result::StepResult;

/// What the event `name` with the JSON `data` means for a run of `kind` whose id is `own_run`
/// once it is known. An event of a run nested in it (a workflow's step, a nested workflow)
/// counts only when it is a tool call.
pub(crate) fn parse(
    kind: Kind,
    name: &str,
    data: &str,
    own_run: Option<&str>,
) -> Result<RunEvent, serde_json::Error> {
    let data: EventData = serde_json::from_str(data)?;
    let own = data.nested_depth == 0
        && match (own_run, data.run_id.as_deref()) {
            (Some(own_run), Some(run_id)) => own_run == run_id,
            _ => true,
        };

    Ok(match (kind, name) {
        (_, "ToolCallStarted") => tool_started(data),
        (_, "error") => RunEvent::Failed(data.error.unwrap_or_else(no_reason)),
        (Kind::Agent, "RunStarted") | (Kind::Workflow, "WorkflowStarted") if own => {
            data.run_id.map_or(RunEvent::Ignored, RunEvent::Started)
        }
        (Kind::Agent, "RunCompleted") if own => answer(data.content.as_ref()),
        (Kind::Workflow, "WorkflowCompleted") if own => {
            match failed_step(data.step_results.as_deref().unwrap_or_default()) {
                Some(failed) => RunEvent::Failed(failed),
                None => answer(data.content.as_ref()),
            }
        }
        (Kind::Agent, "RunError") if own => {
            RunEvent::Failed(data.content.as_ref().map_or_else(no_reason, text_of))
        }
        (Kind::Workflow, "WorkflowError") if own => {
            RunEvent::Failed(data.error.unwrap_or_else(no_reason))
        }
        (Kind::Agent, "RunCancelled") | (Kind::Workflow, "WorkflowCancelled") if own => {
            RunEvent::Cancelled(data.reason.unwrap_or_else(no_reason))
        }
        (Kind::Agent, "RunPaused") | (Kind::Workflow, "WorkflowPaused") if own => RunEvent::Paused,
        _ => RunEvent::Ignored,
    })
}

fn tool_started(data: EventData) -> RunEvent {
    let Some(tool) = data.tool else {
        return RunEvent::Ignored;
    };
    let Some(name) = tool.tool_name else {
        return RunEvent::Ignored;
    };
    RunEvent::ToolStarted {
        call_id: tool.tool_call_id.unwrap_or_else(|| name.clone()),
        name,
    }
}

fn answer(content: Option<&Value>) -> RunEvent {
    match content.map(text_of) {
        Some(text) if !text.trim().is_empty() => RunEvent::Done(text),
        _ => RunEvent::Empty,
    }
}

/// A string as itself, a structured answer as its JSON, nothing as empty.
fn text_of(content: &Value) -> String {
    match content {
        Value::Null => String::new(),
        Value::String(text) => text.clone(),
        other => other.to_string(),
    }
}

/// Agno's default runs a failed step again, skips it and ends the workflow well, so a step that
/// did not succeed fails the run here.
fn failed_step(steps: &[StepResult]) -> Option<String> {
    steps.iter().find_map(|step| {
        if step.success == Some(false) {
            let name = step.step_name.as_deref().unwrap_or("with no name");
            let reason = step
                .error
                .clone()
                .or_else(|| step.content.as_ref().map(text_of))
                .unwrap_or_else(no_reason);
            return Some(format!("the step {name} failed: {reason}"));
        }
        failed_step(step.steps.as_deref().unwrap_or_default())
    })
}

fn no_reason() -> String {
    "no reason given".to_owned()
}

#[cfg(test)]
mod tests {
    use super::*;

    fn agent(name: &str, data: &str, own_run: Option<&str>) -> RunEvent {
        parse(Kind::Agent, name, data, own_run).unwrap()
    }

    fn workflow(name: &str, data: &str) -> RunEvent {
        parse(Kind::Workflow, name, data, Some("w1")).unwrap()
    }

    #[test]
    fn an_agent_run_starts_with_its_id() {
        let event = agent(
            "RunStarted",
            r#"{"event":"RunStarted","run_id":"r1","agent_id":"helper","model":"gpt"}"#,
            None,
        );
        assert_eq!(event, RunEvent::Started("r1".to_owned()));
    }

    #[test]
    fn a_tool_call_names_the_tool() {
        let event = agent(
            "ToolCallStarted",
            r#"{"event":"ToolCallStarted","run_id":"r1","tool":{"tool_call_id":"call_1","tool_name":"find_order","tool_args":{}}}"#,
            Some("r1"),
        );
        assert_eq!(
            event,
            RunEvent::ToolStarted {
                call_id: "call_1".to_owned(),
                name: "find_order".to_owned()
            }
        );
    }

    #[test]
    fn the_completed_run_gives_its_content() {
        let event = agent(
            "RunCompleted",
            r#"{"event":"RunCompleted","run_id":"r1","content":"Order 1001 shipped.","content_type":"str"}"#,
            Some("r1"),
        );
        assert_eq!(event, RunEvent::Done("Order 1001 shipped.".to_owned()));
    }

    #[test]
    fn a_structured_answer_is_its_json() {
        let event = agent(
            "RunCompleted",
            r#"{"event":"RunCompleted","run_id":"r1","content":{"order":"1001"},"content_type":"OrderAnswer"}"#,
            Some("r1"),
        );
        assert_eq!(event, RunEvent::Done(r#"{"order":"1001"}"#.to_owned()));
    }

    #[test]
    fn a_blank_answer_is_empty() {
        let event = agent(
            "RunCompleted",
            r#"{"event":"RunCompleted","run_id":"r1","content":"  "}"#,
            Some("r1"),
        );
        assert_eq!(event, RunEvent::Empty);
    }

    #[test]
    fn another_runs_end_is_not_the_answer() {
        let event = agent(
            "RunCompleted",
            r#"{"event":"RunCompleted","run_id":"r2","content":"inner"}"#,
            Some("r1"),
        );
        assert_eq!(event, RunEvent::Ignored);
    }

    #[test]
    fn a_run_error_gives_its_content_as_the_reason() {
        let event = agent(
            "RunError",
            r#"{"event":"RunError","run_id":"r1","content":"model overloaded","error_type":"model"}"#,
            Some("r1"),
        );
        assert_eq!(event, RunEvent::Failed("model overloaded".to_owned()));
    }

    #[test]
    fn the_stream_error_frame_fails_the_run() {
        let event = agent(
            "error",
            r#"{"event":"error","error":"event stream unavailable"}"#,
            None,
        );
        assert_eq!(
            event,
            RunEvent::Failed("event stream unavailable".to_owned())
        );
    }

    #[test]
    fn a_pause_and_a_cancel_end_the_run() {
        assert_eq!(
            agent(
                "RunPaused",
                r#"{"event":"RunPaused","run_id":"r1"}"#,
                Some("r1")
            ),
            RunEvent::Paused
        );
        assert_eq!(
            agent(
                "RunCancelled",
                r#"{"event":"RunCancelled","run_id":"r1","reason":"cancelled by user"}"#,
                Some("r1")
            ),
            RunEvent::Cancelled("cancelled by user".to_owned())
        );
    }

    #[test]
    fn a_workflow_ends_with_its_last_steps_content() {
        let event = workflow(
            "WorkflowCompleted",
            r#"{"event":"WorkflowCompleted","run_id":"w1","content":"Draft ready.","step_results":[{"step_name":"draft","success":true,"content":"Draft ready."}]}"#,
        );
        assert_eq!(event, RunEvent::Done("Draft ready.".to_owned()));
    }

    #[test]
    fn a_failed_step_inside_a_parallel_fails_the_workflow() {
        let event = workflow(
            "WorkflowCompleted",
            r#"{"event":"WorkflowCompleted","run_id":"w1","content":"done","step_results":[{"step_name":"both","success":true,"steps":[{"step_name":"find_drawing","success":false,"error":"no drawing"}]}]}"#,
        );
        assert_eq!(
            event,
            RunEvent::Failed("the step find_drawing failed: no drawing".to_owned())
        );
    }

    #[test]
    fn a_step_agents_end_is_not_the_workflows_answer() {
        let event = workflow(
            "RunCompleted",
            r#"{"event":"RunCompleted","run_id":"a1","workflow_run_id":"w1","content":"step answer"}"#,
        );
        assert_eq!(event, RunEvent::Ignored);
    }

    #[test]
    fn a_nested_workflows_end_is_not_the_answer() {
        let event = workflow(
            "WorkflowCompleted",
            r#"{"event":"WorkflowCompleted","run_id":"w1","nested_depth":1,"content":"inner"}"#,
        );
        assert_eq!(event, RunEvent::Ignored);
    }

    #[test]
    fn a_workflow_error_gives_its_error() {
        let event = workflow(
            "WorkflowError",
            r#"{"event":"WorkflowError","run_id":"w1","error":"input refused"}"#,
        );
        assert_eq!(event, RunEvent::Failed("input refused".to_owned()));
    }
}
