/// A model record as setup wants it. Fields not named here are left as they are on an update.
#[derive(Debug, Clone, PartialEq, Eq, Default)]
pub struct ModelSpec {
    pub id: String,
    pub name: String,
    /// The model this one is built on. `None` makes a record for the provider's own model.
    pub base_model_id: Option<String>,
    pub system_prompt: Option<String>,
    /// Tool ids, such as `server:mcp:<connection id>` or a Python tool's id.
    pub tool_ids: Vec<String>,
    /// The model's picture as a `data:image/...;base64,...` URI. `None` leaves the picture as it is.
    pub profile_image_url: Option<String>,
    /// Kept out of the model list; for a base model that is only built upon.
    pub hidden: bool,
    /// Groups that may use the model.
    pub read_group_ids: Vec<String>,
}
