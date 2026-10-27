use serde_json::{Map, Value, json};

use crate::model_records::ModelParams;
use crate::models::{ApiType, ModelReasoningEffort};

/// Writes the effort into the params, and removes the one of the other form. The rest of the
/// params, and the rest of `custom_params`, stay.
pub(crate) fn write(params: &mut ModelParams, wanted: &ModelReasoningEffort) {
    match wanted {
        ModelReasoningEffort::Keep => {}
        ModelReasoningEffort::Clear => {
            params.reasoning_effort = None;
            set_custom(params, None);
        }
        ModelReasoningEffort::Set {
            effort,
            api_type: ApiType::ChatCompletions,
        } => {
            params.reasoning_effort = Some(effort.clone());
            set_custom(params, None);
        }
        ModelReasoningEffort::Set {
            effort,
            api_type: ApiType::Responses,
        } => {
            params.reasoning_effort = None;
            set_custom(params, Some(effort));
        }
    }
}

/// Whether the params already hold the effort, in the form the spec asks for.
pub(crate) fn is_current(params: &ModelParams, wanted: &ModelReasoningEffort) -> bool {
    let chat = params.reasoning_effort.as_deref();
    let responses = custom(params);
    match wanted {
        ModelReasoningEffort::Keep => true,
        ModelReasoningEffort::Clear => chat.is_none() && responses.is_none(),
        ModelReasoningEffort::Set {
            effort,
            api_type: ApiType::ChatCompletions,
        } => chat == Some(effort) && responses.is_none(),
        ModelReasoningEffort::Set {
            effort,
            api_type: ApiType::Responses,
        } => chat.is_none() && responses == Some(effort),
    }
}

/// `custom_params.reasoning.effort`: Open WebUI merges `custom_params` into the request as they
/// are, which is how the responses form gets through its parameter mapping.
fn custom(params: &ModelParams) -> Option<&str> {
    params
        .custom_params
        .as_ref()?
        .get("reasoning")?
        .get("effort")?
        .as_str()
}

fn set_custom(params: &mut ModelParams, effort: Option<&str>) {
    let custom = params.custom_params.get_or_insert_with(Map::new);
    match effort {
        Some(effort) => match custom.get_mut("reasoning").and_then(Value::as_object_mut) {
            Some(reasoning) => {
                reasoning.insert("effort".to_owned(), json!(effort));
            }
            None => {
                custom.insert("reasoning".to_owned(), json!({"effort": effort}));
            }
        },
        None => {
            if let Some(reasoning) = custom.get_mut("reasoning").and_then(Value::as_object_mut) {
                reasoning.remove("effort");
                if reasoning.is_empty() {
                    custom.remove("reasoning");
                }
            }
        }
    }
    if custom.is_empty() {
        params.custom_params = None;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn params(value: Value) -> ModelParams {
        serde_json::from_value(value).unwrap()
    }

    fn set(effort: &str, api_type: ApiType) -> ModelReasoningEffort {
        ModelReasoningEffort::Set {
            effort: effort.into(),
            api_type,
        }
    }

    fn json_of(params: &ModelParams) -> Value {
        serde_json::to_value(params).unwrap()
    }

    // The provider's own answers, from the first install that sent the chat form to responses
    // connections: OpenAI "In the Responses API, this parameter has moved to 'reasoning.effort'".
    #[test]
    fn a_responses_effort_goes_to_custom_params_and_removes_the_chat_form_written_before() {
        let mut saved = params(json!({"temperature": 0.2, "reasoning_effort": "low"}));

        write(&mut saved, &set("low", ApiType::Responses));

        assert_eq!(
            json_of(&saved),
            json!({"temperature": 0.2, "custom_params": {"reasoning": {"effort": "low"}}})
        );
    }

    #[test]
    fn a_chat_effort_goes_to_the_param_and_removes_the_responses_form() {
        let mut saved = params(json!({
            "custom_params": {"reasoning": {"effort": "high"}},
        }));

        write(&mut saved, &set("low", ApiType::ChatCompletions));

        assert_eq!(json_of(&saved), json!({"reasoning_effort": "low"}));
    }

    #[test]
    fn the_rest_of_custom_params_and_of_reasoning_stays() {
        let mut saved = params(json!({
            "custom_params": {"verbosity": "low", "reasoning": {"summary": "auto", "effort": "high"}},
        }));

        write(&mut saved, &set("medium", ApiType::Responses));
        assert_eq!(
            json_of(&saved)["custom_params"],
            json!({"verbosity": "low", "reasoning": {"summary": "auto", "effort": "medium"}})
        );

        write(&mut saved, &ModelReasoningEffort::Clear);
        assert_eq!(
            json_of(&saved)["custom_params"],
            json!({"verbosity": "low", "reasoning": {"summary": "auto"}})
        );
    }

    #[test]
    fn clearing_removes_both_forms_and_keeping_removes_none() {
        let both = || {
            params(json!({
                "reasoning_effort": "high",
                "custom_params": {"reasoning": {"effort": "high"}},
            }))
        };
        let mut cleared = both();
        let mut kept = both();

        write(&mut cleared, &ModelReasoningEffort::Clear);
        write(&mut kept, &ModelReasoningEffort::Keep);

        assert_eq!(json_of(&cleared), json!({}));
        assert_eq!(json_of(&kept), json_of(&both()));
    }

    #[test]
    fn the_effort_counts_by_what_the_spec_asks() {
        let chat = params(json!({"reasoning_effort": "low"}));
        let responses = params(json!({"custom_params": {"reasoning": {"effort": "low"}}}));
        let none = params(json!({}));

        assert!(is_current(&chat, &set("low", ApiType::ChatCompletions)));
        assert!(!is_current(&chat, &set("high", ApiType::ChatCompletions)));
        assert!(!is_current(&chat, &set("low", ApiType::Responses)));
        assert!(is_current(&responses, &set("low", ApiType::Responses)));
        assert!(!is_current(
            &responses,
            &set("low", ApiType::ChatCompletions)
        ));
        assert!(!is_current(&none, &set("low", ApiType::Responses)));
        assert!(!is_current(&chat, &ModelReasoningEffort::Clear));
        assert!(!is_current(&responses, &ModelReasoningEffort::Clear));
        assert!(is_current(&none, &ModelReasoningEffort::Clear));
        assert!(is_current(&chat, &ModelReasoningEffort::Keep));
    }
}
