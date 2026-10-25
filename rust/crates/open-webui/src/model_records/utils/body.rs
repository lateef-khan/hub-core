use crate::model_records::ModelRecord;
use crate::models::{AccessGrant, ModelSpec};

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
    if let Some(picture) = &spec.profile_image_url {
        record.meta.profile_image_url = Some(picture.clone());
    }
    if let Some(prompt) = &spec.system_prompt {
        record.params.system = Some(prompt.clone());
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

    use super::*;

    // Setup in the experiment rewrote `meta.toolIds` of a saved model and posted the record
    // back; the rest of the record stayed.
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
}
