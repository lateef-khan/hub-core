use serde_json::Value;

use super::body::grants;
use super::effort;
use crate::model_records::ModelRecord;
use crate::models::{AccessGrant, ModelSpec, ModelTerminal};

/// Whether the saved record already holds everything the spec names, so no write is needed.
/// What the spec does not name (image, description, dates) does not count.
pub(crate) fn is_current(saved: &ModelRecord, spec: &ModelSpec) -> bool {
    saved.name == spec.name
        && saved.base_model_id == spec.base_model_id
        && saved.is_active
        && saved.meta.tool_ids == spec.tool_ids
        && saved.meta.hidden == spec.hidden
        && saved.meta.serves == spec.serves
        && spec
            .filter_ids
            .as_ref()
            .is_none_or(|ids| saved.meta.filter_ids.as_deref().unwrap_or_default() == ids)
        && spec
            .profile_image_url
            .as_ref()
            .is_none_or(|picture| saved.meta.profile_image_url.as_ref() == Some(picture))
        && spec
            .system_prompt
            .as_ref()
            .is_none_or(|prompt| saved.params.system.as_ref() == Some(prompt))
        && spec
            .function_calling
            .as_ref()
            .is_none_or(|mode| saved.params.function_calling.as_ref() == Some(mode))
        && spec
            .compact_token_threshold
            .is_none_or(|threshold| saved.params.compact_token_threshold == Some(threshold))
        && spec.capabilities.as_ref().is_none_or(|wanted| {
            let saved = saved.meta.capabilities.clone().unwrap_or_default();
            wanted
                .file_context
                .is_none_or(|on| saved.file_context == Some(on))
                && wanted
                    .citations
                    .is_none_or(|on| saved.citations == Some(on))
                && wanted
                    .file_upload
                    .is_none_or(|on| saved.file_upload == Some(on))
        })
        && spec.skills_tool.is_none_or(|on| {
            // Open WebUI reads a switch it does not find as on.
            saved
                .meta
                .builtin_tools
                .as_ref()
                .and_then(|tools| tools.skills)
                .unwrap_or(true)
                == on
        })
        && spec.builtin_tools.iter().all(|(tool, on)| {
            // Open WebUI reads a switch it does not find as on.
            saved
                .meta
                .builtin_tools
                .as_ref()
                .and_then(|tools| tools.extra.get(tool.key()))
                .and_then(Value::as_bool)
                .unwrap_or(true)
                == *on
        })
        && effort::is_current(&saved.params, &spec.reasoning_effort)
        && match &spec.terminal {
            ModelTerminal::Keep => true,
            ModelTerminal::Use(id) => saved.meta.terminal_id.as_ref() == Some(id),
            ModelTerminal::Drop(id) => saved.meta.terminal_id.as_ref() != Some(id),
        }
        && AccessGrant::same_set(&saved.access_grants, &grants(spec))
}

#[cfg(test)]
mod tests {
    use std::collections::BTreeMap;

    use serde_json::{Value, json};

    use super::*;
    use crate::models::{
        ApiType, BuiltinTool, ModelCapabilities, ModelReasoningEffort, ModelTerminal,
    };

    fn spec() -> ModelSpec {
        ModelSpec {
            id: "guest".into(),
            name: "Guest".into(),
            base_model_id: Some("base".into()),
            system_prompt: Some("You are the public assistant.".into()),
            tool_ids: vec!["server:mcp:dab-guest".into()],
            read_group_ids: vec!["g1".into(), "g2".into()],
            ..ModelSpec::default()
        }
    }

    // A record as Open WebUI keeps it: the fields the spec names, plus dates, an owner and ids
    // on the grants that the spec does not name.
    fn saved() -> Value {
        json!({
            "id": "guest", "name": "Guest", "user_id": "u1", "base_model_id": "base",
            "is_active": true, "updated_at": 1790000000, "created_at": 1790000000,
            "meta": {"description": "Public agent", "toolIds": ["server:mcp:dab-guest"]},
            "params": {"system": "You are the public assistant.", "temperature": 0.2},
            "access_grants": [
                {"id": "a2", "principal_type": "group", "principal_id": "g2", "permission": "read", "created_at": 1790000000},
                {"id": "a1", "principal_type": "group", "principal_id": "g1", "permission": "read", "created_at": 1790000000},
            ],
        })
    }

    fn record(saved: Value) -> ModelRecord {
        serde_json::from_value(saved).unwrap()
    }

    #[test]
    fn a_record_with_everything_the_spec_names_is_current() {
        assert!(is_current(&record(saved()), &spec()));
    }

    #[test]
    fn another_tool_list_is_not_current() {
        let mut saved = saved();
        saved["meta"]["toolIds"] = json!(["server:mcp:dab-staff"]);

        assert!(!is_current(&record(saved), &spec()));
    }

    #[test]
    fn a_changed_picture_is_not_current_and_an_unnamed_picture_does_not_count() {
        let mut saved = saved();
        saved["meta"]["profile_image_url"] = json!("data:image/png;base64,AAAA");
        let with_picture = ModelSpec {
            profile_image_url: Some("data:image/png;base64,AAAA".into()),
            ..spec()
        };
        let other_picture = ModelSpec {
            profile_image_url: Some("data:image/png;base64,BBBB".into()),
            ..spec()
        };

        assert!(is_current(&record(saved.clone()), &with_picture));
        assert!(!is_current(&record(saved.clone()), &other_picture));
        assert!(is_current(&record(saved), &spec()));
    }

    #[test]
    fn native_calling_and_the_capabilities_count_only_when_the_spec_names_them() {
        let wanted = ModelSpec {
            function_calling: Some("native".into()),
            capabilities: Some(ModelCapabilities {
                file_context: Some(false),
                ..ModelCapabilities::default()
            }),
            ..spec()
        };
        let mut done = saved();
        done["params"]["function_calling"] = json!("native");
        done["meta"]["capabilities"] = json!({"file_context": false, "vision": true});
        let mut other_mode = done.clone();
        other_mode["params"]["function_calling"] = json!("legacy");
        let mut switch_on = done.clone();
        switch_on["meta"]["capabilities"]["file_context"] = json!(true);

        assert!(is_current(&record(done.clone()), &wanted));
        assert!(!is_current(&record(saved()), &wanted));
        assert!(!is_current(&record(other_mode), &wanted));
        assert!(!is_current(&record(switch_on), &wanted));
        assert!(is_current(&record(done), &spec()));
    }

    #[test]
    fn another_prompt_is_not_current() {
        let mut saved = saved();
        saved["params"]["system"] = json!("Old prompt.");

        assert!(!is_current(&record(saved), &spec()));
    }

    #[test]
    fn a_missing_group_grant_is_not_current() {
        let mut saved = saved();
        saved["access_grants"] =
            json!([{"principal_type": "group", "principal_id": "g1", "permission": "read"}]);

        assert!(!is_current(&record(saved), &spec()));
    }

    #[test]
    fn the_terminal_counts_by_what_the_spec_asks() {
        let with = |terminal| ModelSpec { terminal, ..spec() };
        let mut open = saved();
        open["meta"]["terminalId"] = json!("hub-terminal");
        let ours = || ModelTerminal::Use("hub-terminal".into());
        let drop_ours = || ModelTerminal::Drop("hub-terminal".into());

        assert!(is_current(&record(open.clone()), &with(ours())));
        assert!(!is_current(&record(saved()), &with(ours())));
        assert!(!is_current(&record(open.clone()), &with(drop_ours())));
        assert!(is_current(&record(saved()), &with(drop_ours())));
        assert!(is_current(&record(open), &with(ModelTerminal::Keep)));
    }

    #[test]
    fn the_skills_tool_counts_by_what_the_spec_asks_and_a_missing_switch_is_on() {
        let with = |skills_tool| ModelSpec {
            skills_tool,
            ..spec()
        };
        let mut off = saved();
        off["meta"]["builtinTools"] = json!({"skills": false});

        assert!(is_current(&record(off.clone()), &with(Some(false))));
        assert!(!is_current(&record(off.clone()), &with(Some(true))));
        assert!(!is_current(&record(saved()), &with(Some(false))));
        assert!(is_current(&record(saved()), &with(Some(true))));
        assert!(is_current(&record(off), &with(None)));
    }

    #[test]
    fn a_built_in_tool_counts_by_what_the_spec_asks_and_a_missing_switch_is_on() {
        let with = |on| ModelSpec {
            builtin_tools: BTreeMap::from([(BuiltinTool::UserInput, on)]),
            ..spec()
        };
        let mut off = saved();
        off["meta"]["builtinTools"] = json!({"user_input": false});

        assert!(is_current(&record(off.clone()), &with(false)));
        assert!(!is_current(&record(off), &with(true)));
        assert!(!is_current(&record(saved()), &with(false)));
        assert!(is_current(&record(saved()), &with(true)));
        assert!(is_current(&record(saved()), &spec()));
    }

    #[test]
    fn who_the_model_serves_counts_and_a_saved_one_the_spec_drops_is_not_current() {
        let with = |serves: Option<&str>| ModelSpec {
            serves: serves.map(Into::into),
            ..spec()
        };
        let mut serving = saved();
        serving["meta"]["serves"] = json!("the public");

        assert!(is_current(
            &record(serving.clone()),
            &with(Some("the public"))
        ));
        assert!(!is_current(
            &record(serving.clone()),
            &with(Some("dealers"))
        ));
        assert!(!is_current(&record(serving), &with(None)));
        assert!(!is_current(&record(saved()), &with(Some("the public"))));
    }

    #[test]
    fn a_saved_effort_of_the_other_form_is_not_current() {
        let wanted = ModelSpec {
            reasoning_effort: ModelReasoningEffort::Set {
                effort: "low".into(),
                api_type: ApiType::Responses,
            },
            ..spec()
        };
        let mut stale = saved();
        stale["params"]["reasoning_effort"] = json!("low");
        let mut done = saved();
        done["params"]["custom_params"] = json!({"reasoning": {"effort": "low"}});

        assert!(!is_current(&record(stale), &wanted));
        assert!(is_current(&record(done), &wanted));
    }
}
