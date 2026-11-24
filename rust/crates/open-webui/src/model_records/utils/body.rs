use serde_json::Value;

use super::effort;
use crate::model_records::ModelRecord;
use crate::models::{AccessGrant, ModelSpec, ModelTerminal};

/// The record that makes or updates the model. With the `existing` record, what the spec does
/// not name (image, description, other parameters) stays as it is.
pub(crate) fn model_body(existing: Option<ModelRecord>, spec: &ModelSpec) -> ModelRecord {
    let mut record = existing.unwrap_or_default();
    record.id.clone_from(&spec.id);
    record.name.clone_from(&spec.name);
    record.base_model_id.clone_from(&spec.base_model_id);
    record.is_active = true;
    record.meta.tool_ids.clone_from(&spec.tool_ids);
    record.meta.hidden = spec.hidden;
    record.meta.serves.clone_from(&spec.serves);
    if let Some(ids) = &spec.filter_ids
        && (!ids.is_empty() || record.meta.filter_ids.is_some())
    {
        record.meta.filter_ids = Some(ids.clone());
    }
    if let Some(picture) = &spec.profile_image_url {
        record.meta.profile_image_url = Some(picture.clone());
    }
    if let Some(prompt) = &spec.system_prompt {
        record.params.system = Some(prompt.clone());
    }
    if let Some(mode) = &spec.function_calling {
        record.params.function_calling = Some(mode.clone());
    }
    if let Some(threshold) = spec.compact_token_threshold {
        record.params.compact_token_threshold = Some(threshold);
    }
    if let Some(on) = spec.skills_tool {
        record
            .meta
            .builtin_tools
            .get_or_insert_with(Default::default)
            .skills = Some(on);
    }
    for (tool, on) in &spec.builtin_tools {
        record
            .meta
            .builtin_tools
            .get_or_insert_with(Default::default)
            .extra
            .insert(tool.key().to_owned(), Value::Bool(*on));
    }
    effort::write(&mut record.params, &spec.reasoning_effort);
    match &spec.terminal {
        ModelTerminal::Keep => {}
        ModelTerminal::Use(id) => record.meta.terminal_id = Some(id.clone()),
        ModelTerminal::Drop(id) => {
            if record.meta.terminal_id.as_ref() == Some(id) {
                record.meta.terminal_id = None;
            }
        }
    }
    if let Some(wanted) = &spec.capabilities {
        let saved = record
            .meta
            .capabilities
            .get_or_insert_with(Default::default);
        saved.file_context = wanted.file_context.or(saved.file_context);
        saved.citations = wanted.citations.or(saved.citations);
        saved.file_upload = wanted.file_upload.or(saved.file_upload);
    }
    record.access_grants = grants(spec);
    record
}

/// The grants the spec asks for.
pub(crate) fn grants(spec: &ModelSpec) -> Vec<AccessGrant> {
    spec.read_group_ids
        .iter()
        .map(AccessGrant::group_read)
        .collect()
}

#[cfg(test)]
mod tests {
    use serde_json::json;

    use std::collections::BTreeMap;

    use super::*;
    use crate::models::{
        ApiType, BuiltinTool, ModelCapabilities, ModelReasoningEffort, ModelTerminal,
    };

    // Setup rewrote `meta.toolIds` of a saved model and posted the record back; the rest stayed.
    #[test]
    fn an_update_replaces_tool_ids_and_keeps_the_rest_of_the_record() {
        let existing = serde_json::from_value(json!({
            "id": "guest", "name": "Guest", "user_id": "u1",
            "meta": {"description": "Public agent", "toolIds": ["server:mcp:old"]},
            "params": {"temperature": 0.2},
        }))
        .unwrap();
        let spec = ModelSpec {
            id: "guest".into(),
            name: "Guest".into(),
            base_model_id: Some("gpt-6-luna".into()),
            system_prompt: Some("You are the public assistant.".into()),
            tool_ids: vec!["server:mcp:dab-guest".into()],
            read_group_ids: vec!["g1".into()],
            ..ModelSpec::default()
        };

        let body = serde_json::to_value(model_body(Some(existing), &spec)).unwrap();

        assert_eq!(body["meta"]["toolIds"], json!(["server:mcp:dab-guest"]));
        assert_eq!(body["meta"]["description"], "Public agent");
        assert_eq!(
            body["params"],
            json!({"temperature": 0.2, "system": "You are the public assistant."})
        );
        assert_eq!(body["base_model_id"], "gpt-6-luna");
        assert_eq!(body["user_id"], "u1");
        assert_eq!(
            body["access_grants"],
            json!([{"principal_type": "group", "principal_id": "g1", "permission": "read"}])
        );
    }

    #[test]
    fn native_calling_and_the_capabilities_are_written_and_the_other_switches_stay() {
        let existing = serde_json::from_value(json!({
            "id": "guest", "name": "Guest",
            "meta": {"capabilities": {"vision": false, "citations": true}},
            "params": {"temperature": 0.2},
        }))
        .unwrap();
        let spec = ModelSpec {
            id: "guest".into(),
            name: "Guest".into(),
            function_calling: Some("native".into()),
            compact_token_threshold: Some(60000),
            capabilities: Some(ModelCapabilities {
                file_context: Some(false),
                citations: Some(false),
                file_upload: Some(true),
                ..ModelCapabilities::default()
            }),
            ..ModelSpec::default()
        };

        let body = serde_json::to_value(model_body(Some(existing), &spec)).unwrap();

        assert_eq!(
            body["meta"]["capabilities"],
            json!({"file_context": false, "citations": false, "file_upload": true, "vision": false})
        );
        assert_eq!(
            body["params"],
            json!({"temperature": 0.2, "function_calling": "native", "compact_token_threshold": 60000})
        );
    }

    #[test]
    fn a_picture_in_the_spec_is_written_into_meta_next_to_the_rest() {
        let existing = serde_json::from_value(json!({
            "id": "guest", "name": "Guest",
            "meta": {"description": "Public agent", "profile_image_url": "/static/favicon.png"},
        }))
        .unwrap();
        let spec = ModelSpec {
            id: "guest".into(),
            name: "Guest".into(),
            profile_image_url: Some("data:image/png;base64,AAAA".into()),
            ..ModelSpec::default()
        };

        let body = serde_json::to_value(model_body(Some(existing), &spec)).unwrap();

        assert_eq!(
            body["meta"]["profile_image_url"],
            "data:image/png;base64,AAAA"
        );
        assert_eq!(body["meta"]["description"], "Public agent");
    }

    // Open WebUI v0.13.0's model editor saves the terminal a chat with the model opens as
    // `meta.terminalId`.
    #[test]
    fn a_terminal_is_written_to_meta_next_to_the_rest() {
        let existing = serde_json::from_value(json!({
            "id": "admin", "name": "Admin", "meta": {"description": "Staff agent"},
        }))
        .unwrap();
        let spec = ModelSpec {
            id: "admin".into(),
            name: "Admin".into(),
            terminal: ModelTerminal::Use("hub-terminal".into()),
            ..ModelSpec::default()
        };

        let body = serde_json::to_value(model_body(Some(existing), &spec)).unwrap();

        assert_eq!(body["meta"]["terminalId"], "hub-terminal");
        assert_eq!(body["meta"]["description"], "Staff agent");
    }

    #[test]
    fn dropping_a_terminal_removes_only_the_one_it_names() {
        let saved = |terminal: &str| {
            serde_json::from_value(json!({
                "id": "admin", "name": "Admin", "meta": {"terminalId": terminal},
            }))
            .unwrap()
        };
        let spec = ModelSpec {
            id: "admin".into(),
            name: "Admin".into(),
            terminal: ModelTerminal::Drop("hub-terminal".into()),
            ..ModelSpec::default()
        };

        let ours = serde_json::to_value(model_body(Some(saved("hub-terminal")), &spec)).unwrap();
        let theirs =
            serde_json::to_value(model_body(Some(saved("their-terminal")), &spec)).unwrap();

        assert_eq!(ours["meta"].get("terminalId"), None);
        assert_eq!(theirs["meta"]["terminalId"], "their-terminal");
    }

    #[test]
    fn keeping_the_terminal_leaves_a_saved_one() {
        let existing = serde_json::from_value(json!({
            "id": "admin", "name": "Admin", "meta": {"terminalId": "their-terminal"},
        }))
        .unwrap();
        let spec = ModelSpec {
            id: "admin".into(),
            name: "Admin".into(),
            ..ModelSpec::default()
        };

        let body = serde_json::to_value(model_body(Some(existing), &spec)).unwrap();

        assert_eq!(body["meta"]["terminalId"], "their-terminal");
    }

    // Open WebUI v0.13.0 reads `meta.builtinTools.skills` (middleware.py, tools.py); a switch it
    // does not find is on.
    #[test]
    fn the_skills_tool_is_written_to_meta_and_the_other_built_in_tools_stay() {
        let existing = serde_json::from_value(json!({
            "id": "guest", "name": "Guest",
            "meta": {"builtinTools": {"knowledge": false}},
        }))
        .unwrap();
        let spec = ModelSpec {
            id: "guest".into(),
            name: "Guest".into(),
            skills_tool: Some(false),
            ..ModelSpec::default()
        };

        let body = serde_json::to_value(model_body(Some(existing), &spec)).unwrap();

        assert_eq!(
            body["meta"]["builtinTools"],
            json!({"skills": false, "knowledge": false})
        );
    }

    // Open WebUI v0.13.0 reads `meta.builtinTools.<category>` in `get_builtin_tools`
    // (utils/tools.py), and adds `ask_user` unless `user_input` is false.
    #[test]
    fn a_built_in_tool_is_switched_in_meta_and_the_other_switches_stay() {
        let existing = serde_json::from_value(json!({
            "id": "phone", "name": "Phone",
            "meta": {"builtinTools": {"skills": true, "knowledge": false}},
        }))
        .unwrap();
        let spec = ModelSpec {
            id: "phone".into(),
            name: "Phone".into(),
            builtin_tools: BTreeMap::from([
                (BuiltinTool::UserInput, false),
                (BuiltinTool::Time, true),
            ]),
            ..ModelSpec::default()
        };

        let body = serde_json::to_value(model_body(Some(existing), &spec)).unwrap();

        assert_eq!(
            body["meta"]["builtinTools"],
            json!({"skills": true, "knowledge": false, "user_input": false, "time": true})
        );
    }

    #[test]
    fn a_spec_that_names_no_built_in_tool_leaves_them_alone() {
        let existing = serde_json::from_value(json!({
            "id": "phone", "name": "Phone",
            "meta": {"builtinTools": {"user_input": true}},
        }))
        .unwrap();
        let spec = ModelSpec {
            id: "phone".into(),
            name: "Phone".into(),
            ..ModelSpec::default()
        };

        let body = serde_json::to_value(model_body(Some(existing), &spec)).unwrap();

        assert_eq!(body["meta"]["builtinTools"], json!({"user_input": true}));
    }

    #[test]
    fn a_spec_that_does_not_name_the_skills_tool_leaves_it_alone() {
        let spec = ModelSpec {
            id: "guest".into(),
            name: "Guest".into(),
            ..ModelSpec::default()
        };

        let body = serde_json::to_value(model_body(None, &spec)).unwrap();

        assert_eq!(body["meta"].get("builtinTools"), None);
    }

    // The doc router reads `meta.serves`; setup owns the key, so a spec without it takes away the
    // one saved before, and the rest of `meta` stays.
    #[test]
    fn who_the_model_serves_is_written_to_meta_and_a_spec_without_it_takes_it_away() {
        let existing = || {
            serde_json::from_value(json!({
                "id": "guest", "name": "Guest",
                "meta": {"description": "Public agent", "serves": "the public"},
            }))
            .unwrap()
        };
        let with = |serves: Option<&str>| ModelSpec {
            id: "guest".into(),
            name: "Guest".into(),
            serves: serves.map(Into::into),
            ..ModelSpec::default()
        };

        let changed =
            serde_json::to_value(model_body(Some(existing()), &with(Some("dealers")))).unwrap();
        let dropped = serde_json::to_value(model_body(Some(existing()), &with(None))).unwrap();

        assert_eq!(changed["meta"]["serves"], "dealers");
        assert_eq!(changed["meta"]["description"], "Public agent");
        assert_eq!(dropped["meta"].get("serves"), None);
        assert_eq!(dropped["meta"]["description"], "Public agent");
    }

    // Open WebUI v0.13.0 sends `params.reasoning_effort` (a string) on to a chat completions
    // connection (utils/payload.py, apply_model_params_to_body_openai), and the fields of
    // `params.custom_params` to a responses connection, where the provider wants
    // `reasoning.effort`.
    #[test]
    fn an_effort_is_written_to_params_in_the_form_of_the_connection_and_the_old_form_goes() {
        let existing = || {
            serde_json::from_value(json!({
                "id": "phone", "name": "Phone",
                "params": {"temperature": 0.2, "reasoning_effort": "high"},
            }))
            .unwrap()
        };
        let with = |api_type| ModelSpec {
            id: "phone".into(),
            name: "Phone".into(),
            reasoning_effort: ModelReasoningEffort::Set {
                effort: "low".into(),
                api_type,
            },
            ..ModelSpec::default()
        };

        let chat = serde_json::to_value(model_body(
            Some(existing()),
            &with(ApiType::ChatCompletions),
        ))
        .unwrap();
        let responses =
            serde_json::to_value(model_body(Some(existing()), &with(ApiType::Responses))).unwrap();

        assert_eq!(
            chat["params"],
            json!({"temperature": 0.2, "reasoning_effort": "low"})
        );
        assert_eq!(
            responses["params"],
            json!({"temperature": 0.2, "custom_params": {"reasoning": {"effort": "low"}}})
        );
    }
}
