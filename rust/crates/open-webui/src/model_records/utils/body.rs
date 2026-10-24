use serde_json::{Map, Value, json};

use crate::models::{AccessGrant, ModelSpec};

/// The request body that makes or updates the model record. With the `existing` record, what
/// the spec does not name (image, description, other parameters) stays as it is.
pub(crate) fn model_body(existing: Option<Value>, spec: &ModelSpec) -> Value {
    let mut body = match existing {
        Some(Value::Object(record)) => record,
        _ => Map::new(),
    };
    body.insert("id".into(), json!(spec.id));
    body.insert("name".into(), json!(spec.name));
    body.insert("base_model_id".into(), json!(spec.base_model_id));
    body.insert("is_active".into(), json!(true));

    let mut meta = object(body.remove("meta"));
    meta.insert("toolIds".into(), json!(spec.tool_ids));
    meta.insert("hidden".into(), json!(spec.hidden));
    body.insert("meta".into(), Value::Object(meta));

    let mut params = object(body.remove("params"));
    params.extend(spec.params.clone());
    if let Some(prompt) = &spec.system_prompt {
        params.insert("system".into(), json!(prompt));
    }
    body.insert("params".into(), Value::Object(params));

    let grants: Vec<AccessGrant> = spec
        .read_group_ids
        .iter()
        .map(AccessGrant::group_read)
        .collect();
    body.insert("access_grants".into(), json!(grants));
    Value::Object(body)
}

fn object(value: Option<Value>) -> Map<String, Value> {
    match value {
        Some(Value::Object(map)) => map,
        _ => Map::new(),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    // Setup in the experiment rewrote `meta.toolIds` of a saved model and posted the record
    // back; the rest of the record stayed.
    #[test]
    fn an_update_replaces_tool_ids_and_keeps_the_rest_of_the_record() {
        let existing = json!({
            "id": "guest", "name": "Guest", "user_id": "u1",
            "meta": {"description": "Public agent", "toolIds": ["server:mcp:old"]},
            "params": {"temperature": 0.2},
        });
        let spec = ModelSpec {
            id: "guest".into(),
            name: "Guest".into(),
            base_model_id: Some("gpt-6-luna".into()),
            system_prompt: Some("You are the public assistant.".into()),
            tool_ids: vec!["server:mcp:dab-guest".into()],
            read_group_ids: vec!["g1".into()],
            ..ModelSpec::default()
        };

        let body = model_body(Some(existing), &spec);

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
}
