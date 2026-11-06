use crate::models::ToolRun;
use crate::socket::OutputItem;

/// The tools the model called, in order, each with whether it came back. A tool is ok when its
/// result is in the output and neither the call nor the result is marked as anything but
/// `completed`.
pub(crate) fn tool_runs(output: &[OutputItem]) -> Vec<ToolRun> {
    output
        .iter()
        .filter_map(|item| match item {
            OutputItem::FunctionCall {
                call_id,
                name: Some(name),
                status,
                ..
            } => {
                let result = output.iter().find_map(|other| match other {
                    OutputItem::FunctionCallOutput {
                        call_id: result_id,
                        status,
                        ..
                    } if result_id.is_some() && result_id == call_id => Some(status),
                    _ => None,
                });
                Some(ToolRun {
                    name: name.clone(),
                    ok: completed(status.as_deref())
                        && result.is_some_and(|s| completed(s.as_deref())),
                })
            }
            _ => None,
        })
        .collect()
}

fn completed(status: Option<&str>) -> bool {
    status.is_none_or(|status| status == "completed")
}

#[cfg(test)]
mod tests {
    use serde_json::{Value, json};

    use super::*;

    fn output(items: Value) -> Vec<OutputItem> {
        serde_json::from_value(items).unwrap()
    }

    // The call and result items are the ones of the recorded X100 console answer.
    fn recorded() -> Value {
        let log: Vec<Value> = serde_json::from_str(include_str!(
            "../../../tests/fixtures/socket_x100_console.json"
        ))
        .unwrap();
        log[1]["data"]["data"]["output"].clone()
    }

    #[test]
    fn the_recorded_answer_ran_two_tools_and_both_came_back() {
        assert_eq!(
            tool_runs(&output(recorded())),
            [
                ToolRun {
                    name: "dab_find_model".into(),
                    ok: true
                },
                ToolRun {
                    name: "dab_search_parts".into(),
                    ok: true
                },
            ]
        );
    }

    #[test]
    fn a_tool_with_no_result_is_not_ok() {
        let mut items = recorded();
        items.as_array_mut().unwrap().remove(3);

        let runs = tool_runs(&output(items));

        assert_eq!(
            runs.iter().map(|run| run.ok).collect::<Vec<_>>(),
            [true, false]
        );
    }

    #[test]
    fn a_result_marked_failed_is_not_ok() {
        let mut items = recorded();
        items[1]["status"] = json!("failed");

        let runs = tool_runs(&output(items));

        assert_eq!(
            runs.iter().map(|run| run.ok).collect::<Vec<_>>(),
            [false, true]
        );
    }

    #[test]
    fn an_answer_with_no_tools_has_none() {
        assert_eq!(
            tool_runs(&output(json!([{"type": "reasoning"}, {"type": "message"}]))),
            []
        );
    }
}
