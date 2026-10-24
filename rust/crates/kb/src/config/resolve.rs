use serde::Deserialize;

use super::Via;

/// How the model finds a facet's value when the person does not say it.
#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Resolve {
    pub via: Via,
    pub query: String,
    pub read: String,
}
