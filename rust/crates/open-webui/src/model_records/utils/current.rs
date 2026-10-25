use serde::Deserialize;
use serde_json::{Map, Value};

use crate::models::{AccessGrant, ModelSpec};

#[derive(Deserialize)]
struct Saved {
    #[serde(default)]
    name: String,
    #[serde(default)]
    base_model_id: Option<String>,
    #[serde(default)]
    is_active: bool,
    #[serde(default)]
    meta: SavedMeta,
    #[serde(default)]
    params: Map<String, Value>,
    #[serde(default)]
    access_grants: Vec<AccessGrant>,
}

#[derive(Default, Deserialize)]
struct SavedMeta {
    #[serde(default, rename = "toolIds")]
    tool_ids: Vec<String>,
    #[serde(default)]
    hidden: bool,
}

/// Whether the saved record already holds everything the spec names, so no write is needed.
/// What the spec does not name (image, description, dates) does not count.
pub(crate) fn is_current(saved: &Value, spec: &ModelSpec) -> bool {
    let Ok(saved) = Saved::deserialize(saved) else {
        return false;
    };
    let grants: Vec<AccessGrant> = spec
        .read_group_ids
        .iter()
        .map(AccessGrant::group_read)
        .collect();
    saved.name == spec.name
        && saved.base_model_id == spec.base_model_id
        && saved.is_active
        && saved.meta.tool_ids == spec.tool_ids
        && saved.meta.hidden == spec.hidden
        && spec
            .params
            .iter()
            .all(|(key, value)| saved.params.get(key) == Some(value))
        && spec
            .system_prompt
            .as_ref()
            .is_none_or(|prompt| saved.params.get("system") == Some(&Value::from(prompt.as_str())))
        && AccessGrant::same_set(&saved.access_grants, &grants)
}

#[cfg(test)]
mod tests {
    use serde_json::json;

    use super::*;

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

    #[test]
    fn a_record_with_everything_the_spec_names_is_current() {
        assert!(is_current(&saved(), &spec()));
    }

    #[test]
    fn another_tool_list_is_not_current() {
        let mut saved = saved();
        saved["meta"]["toolIds"] = json!(["server:mcp:dab-staff"]);

        assert!(!is_current(&saved, &spec()));
    }

    #[test]
    fn another_prompt_is_not_current() {
        let mut saved = saved();
        saved["params"]["system"] = json!("Old prompt.");

        assert!(!is_current(&saved, &spec()));
    }

    #[test]
    fn a_missing_group_grant_is_not_current() {
        let mut saved = saved();
        saved["access_grants"] =
            json!([{"principal_type": "group", "principal_id": "g1", "permission": "read"}]);

        assert!(!is_current(&saved, &spec()));
    }
}
