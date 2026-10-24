use serde::Serialize;

/// One condition of a conversation filter. The last condition has no `query_operator`;
/// the others have `"AND"` or `"OR"`.
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct FilterCondition {
    pub attribute_key: String,
    pub filter_operator: String,
    pub values: Vec<String>,
    pub query_operator: Option<String>,
}
