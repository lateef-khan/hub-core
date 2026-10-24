use serde::Deserialize;

/// The facet value that finds a facet's value.
#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Via {
    pub key: String,
    pub value: String,
}
