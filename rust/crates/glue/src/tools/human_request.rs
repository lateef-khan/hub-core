use std::collections::BTreeMap;

use serde_json::Value;

/// What the model passes to `request_human`.
#[derive(Debug, Clone, Default, PartialEq, Eq)]
pub struct HumanRequest {
    /// The team that fits, from `list_teams`.
    pub team_id: Option<u64>,
    /// Contact field values the chat already gave, by key.
    pub contact_fields: BTreeMap<String, String>,
    /// The summary staff read before they reply.
    pub summary: String,
}

impl HumanRequest {
    /// Reads the arguments loosely: a model may send a team id of 0 for "none", or a number
    /// where a field wants text.
    pub fn from_args(args: &Value) -> Self {
        let contact_fields = args["contact_fields"]
            .as_object()
            .into_iter()
            .flatten()
            .filter_map(|(key, value)| {
                let text = match value {
                    Value::String(text) => text.clone(),
                    Value::Number(number) => number.to_string(),
                    _ => return None,
                };
                Some((key.clone(), text))
            })
            .collect();
        Self {
            team_id: args["team_id"].as_u64().filter(|id| *id > 0),
            contact_fields,
            summary: args["summary"].as_str().unwrap_or_default().to_owned(),
        }
    }
}

#[cfg(test)]
mod tests {
    use serde_json::json;

    use super::HumanRequest;

    #[test]
    fn a_team_of_zero_means_none_and_numbers_become_text() {
        let request = HumanRequest::from_args(&json!({
            "team_id": 0,
            "contact_fields": { "serial": "SN1", "order": 5512, "nested": { "a": 1 } },
            "summary": "A technician visit",
        }));

        assert_eq!(request.team_id, None);
        assert_eq!(request.contact_fields["serial"], "SN1");
        assert_eq!(request.contact_fields["order"], "5512");
        assert_eq!(request.contact_fields.len(), 2);
        assert_eq!(request.summary, "A technician visit");
    }
}
