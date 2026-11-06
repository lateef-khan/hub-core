use crate::socket::{ChatCompletion, ContentPart, OutputItem, ToolOutput};

/// The text to give back: what the model wrote last, else the chat's `content`, else the text of
/// the last tool result. A model may end on a tool whose result is the whole answer (a
/// transfer's one sentence) and write nothing after it.
pub(crate) fn answer_text(done: &ChatCompletion) -> Option<String> {
    last_message_text(done.output())
        .or_else(|| {
            done.content
                .clone()
                .filter(|content| !content.trim().is_empty())
        })
        .or_else(|| last_tool_text(done.output()))
}

fn last_message_text(output: &[OutputItem]) -> Option<String> {
    let content = output.iter().rev().find_map(|item| match item {
        OutputItem::Message { content } => Some(content),
        _ => None,
    })?;
    let text: String = content
        .iter()
        .filter_map(|part| match part {
            ContentPart::OutputText { text } => Some(text.as_str()),
            ContentPart::Other => None,
        })
        .collect();
    non_blank(text)
}

fn last_tool_text(output: &[OutputItem]) -> Option<String> {
    let last = output
        .iter()
        .rev()
        .find(|item| !matches!(item, OutputItem::Reasoning))?;
    let OutputItem::FunctionCallOutput {
        output: Some(output),
        ..
    } = last
    else {
        return None;
    };
    match output {
        ToolOutput::Text(text) => non_blank(text.clone()),
        ToolOutput::Parts(parts) => non_blank(
            parts
                .iter()
                .filter_map(|part| part.text.as_deref())
                .collect(),
        ),
        ToolOutput::Other(_) => None,
    }
}

fn non_blank(text: String) -> Option<String> {
    (!text.trim().is_empty()).then_some(text)
}

#[cfg(test)]
mod tests {
    use serde_json::{Value, json};

    use super::*;

    fn done(content: &str, output: Value) -> ChatCompletion {
        ChatCompletion {
            done: Some(true),
            content: Some(content.into()),
            output: Some(serde_json::from_value(output).unwrap()),
            error: None,
        }
    }

    // Output items as a recorded run of the guest agent gave them (X100 console).
    #[test]
    fn the_last_message_item_is_the_answer() {
        let output = json!([
            {"type": "function_call", "name": "dab_search_parts", "call_id": "call_eutw6nFXwxYYkHvUXZh3mKl6"},
            {"type": "function_call_output", "call_id": "call_eutw6nFXwxYYkHvUXZh3mKl6",
             "output": [{"type": "input_text", "text": "{\"entity\": \"SearchParts\"}"}]},
            {"type": "message", "role": "assistant", "content": [{"type": "output_text",
             "text": "Yes. The 2021 X100 console is part P000123 and costs $100; it\u{2019}s in stock."}]},
        ]);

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
            answer_text(&done("Goodbye!", json!([]))).as_deref(),
            Some("Goodbye!")
        );
    }

    #[test]
    fn a_transfer_with_no_text_gives_the_tool_result() {
        let output = json!([
            {"type": "reasoning"},
            {"type": "function_call", "name": "transfer_to_staff", "call_id": "call_1"},
            {"type": "function_call_output", "call_id": "call_1",
             "output": [{"type": "input_text", "text": "The caller is put through to a person right after your answer. Tell them in one short sentence that you are connecting them now."}]},
            {"type": "reasoning"},
        ]);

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
            answer_text(&done("  ", json!([{"type": "reasoning"}]))),
            None
        );
    }
}
