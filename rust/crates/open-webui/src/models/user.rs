use serde::Deserialize;
use serde_with::{DefaultOnNull, serde_as};

#[serde_as]
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct User {
    pub id: String,
    pub name: String,
    pub email: String,
    pub role: String,
    #[serde(default)]
    pub profile_image_url: Option<String>,
    /// The groups the user is in. Only the user list sends them; elsewhere this is empty.
    #[serde_as(as = "DefaultOnNull")]
    #[serde(default)]
    pub group_ids: Vec<String>,
}
