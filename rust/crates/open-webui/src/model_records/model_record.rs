use serde::{Deserialize, Serialize};
use serde_json::{Map, Value};

use super::{ModelMeta, ModelParams};
use crate::models::AccessGrant;

/// A model record as Open WebUI keeps it and takes it on a create or update.
#[derive(Debug, Clone, PartialEq, Default, Serialize, Deserialize)]
pub(crate) struct ModelRecord {
    #[serde(default)]
    pub id: String,
    #[serde(default)]
    pub name: String,
    #[serde(default)]
    pub base_model_id: Option<String>,
    #[serde(default)]
    pub is_active: bool,
    #[serde(default)]
    pub meta: ModelMeta,
    #[serde(default)]
    pub params: ModelParams,
    #[serde(default)]
    pub access_grants: Vec<AccessGrant>,
    /// An update posts the whole record back, so what the spec does not name (owner, dates)
    /// is kept.
    #[serde(flatten)]
    pub extra: Map<String, Value>,
}
