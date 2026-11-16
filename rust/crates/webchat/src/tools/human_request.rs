use std::collections::BTreeMap;

use serde::Deserialize;

use super::lenient::Lenient;
use super::request_human_args::RequestHumanArgs;

/// What the model passes to `request_human`.
#[derive(Debug, Clone, Default, PartialEq, Eq, Deserialize)]
#[serde(from = "Lenient<RequestHumanArgs>")]
pub struct HumanRequest {
    /// The team that fits, from `list_teams`.
    pub team_id: Option<u64>,
    /// Contact field values the chat already gave, by key.
    pub contact_fields: BTreeMap<String, String>,
    /// The whole private note staff read before they reply, as the model wrote it from its
    /// documents' template.
    pub summary: String,
}

/// Reads the arguments loosely: a model may send a team id of 0 for "none", or a number where a
/// field wants text.
impl From<Lenient<RequestHumanArgs>> for HumanRequest {
    fn from(args: Lenient<RequestHumanArgs>) -> Self {
        let args = args.fit().unwrap_or_default();
        Self {
            team_id: args.team_id.and_then(Lenient::fit).filter(|id| *id > 0),
            contact_fields: args
                .contact_fields
                .and_then(Lenient::fit)
                .unwrap_or_default()
                .into_iter()
                .filter_map(|(key, value)| Some((key, value.fit()?.into_text())))
                .collect(),
            summary: args.summary.and_then(Lenient::fit).unwrap_or_default(),
        }
    }
}

#[cfg(test)]
mod tests {
    use serde_json::json;

    use super::HumanRequest;

    #[test]
    fn a_team_of_zero_means_none_and_numbers_become_text() {
        let request: HumanRequest = serde_json::from_value(json!({
            "team_id": 0,
            "contact_fields": { "serial": "SN1", "order": 5512, "nested": { "a": 1 } },
            "summary": "A technician visit",
        }))
        .unwrap();

        assert_eq!(request.team_id, None);
        assert_eq!(request.contact_fields["serial"], "SN1");
        assert_eq!(request.contact_fields["order"], "5512");
        assert_eq!(request.contact_fields.len(), 2);
        assert_eq!(request.summary, "A technician visit");
    }
}
