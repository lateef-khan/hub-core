use serde_json::Value;

use super::event::Done;

/// The text to give back: what the model wrote last, else the chat's `content`, else the text of
/// the last tool result. A model may end on a tool whose result is the whole answer (a
/// transfer's one sentence) and write nothing after it.
pub(crate) fn answer_text(done: &Done) -> Option<String> {
    last_message_text(&done.output)
        .or_else(|| {
            done.content
                .clone()
                .filter(|content| !content.trim().is_empty())
        })
        .or_else(|| last_tool_text(&done.output))
}

fn last_message_text(output: &[Value]) -> Option<String> {
    let message = output.iter().rev().find(|item| item["type"] == "message")?;
    let text: String = message["content"]
        .as_array()?
        .iter()
        .filter(|part| part["type"] == "output_text")
        .filter_map(|part| part["text"].as_str())
        .collect();
    non_blank(text)
}

fn last_tool_text(output: &[Value]) -> Option<String> {
    let last = output
        .iter()
        .rev()
        .find(|item| item["type"] != "reasoning")?;
    if last["type"] != "function_call_output" {
        return None;
    }
    match &last["output"] {
        Value::String(text) => non_blank(text.clone()),
        Value::Array(parts) => non_blank(
            parts
                .iter()
                .filter_map(|part| part["text"].as_str())
                .collect(),
        ),
        _ => None,
    }
}

fn non_blank(text: String) -> Option<String> {
    (!text.trim().is_empty()).then_some(text)
}

#[cfg(test)]
mod tests {
    use serde_json::json;

    use super::*;

    fn done(content: &str, output: Vec<Value>) -> Done {
        Done {
            content: Some(content.into()),
            output,
            error: None,
        }
    }

    // Output items as the experiment recorded them (run of the guest agent, X100 console).
    #[test]
    fn the_last_message_item_is_the_answer() {
        let output = vec![
            json!({"type": "function_call", "name": "dab_search_parts", "call_id": "call_eutw6nFXwxYYkHvUXZh3mKl6"}),
            json!({"type": "function_call_output", "call_id": "call_eutw6nFXwxYYkHvUXZh3mKl6",
                   "output": [{"type": "input_text", "text": "{\"entity\": \"SearchParts\"}"}]}),
            json!({"type": "message", "role": "assistant", "content": [{"type": "output_text",
                   "text": "Yes. The 2021 X100 console is part P000123 and costs $100; it\u{2019}s in stock."}]}),
        ];

        assert_eq!(
            answer_text(&done("", output)).as_deref(),
            Some(
                "Yes. The 2021 X100 console is part P000123 and costs $100; it\u{2019}s in stock."
            )
        );
    }

    #[test]
    fn no_message_item_falls_back_to_content() {
        assert_eq!(
            answer_text(&done("Goodbye!", vec![])).as_deref(),
            Some("Goodbye!")
        );
    }

    #[test]
    fn a_transfer_with_no_text_gives_the_tool_result() {
        let output = vec![
            json!({"type": "reasoning"}),
            json!({"type": "function_call", "name": "transfer_to_staff", "call_id": "call_1"}),
            json!({"type": "function_call_output", "call_id": "call_1",
                   "output": [{"type": "input_text", "text": "The caller is put through to a person right after your answer. Tell them in one short sentence that you are connecting them now."}]}),
            json!({"type": "reasoning"}),
        ];

        assert_eq!(
            answer_text(&done("", output)).as_deref(),
            Some(
                "The caller is put through to a person right after your answer. Tell them in one short sentence that you are connecting them now."
            )
        );
    }

    #[test]
    fn nothing_to_say_gives_none() {
        assert_eq!(
            answer_text(&done("  ", vec![json!({"type": "reasoning"})])),
            None
        );
    }
}
