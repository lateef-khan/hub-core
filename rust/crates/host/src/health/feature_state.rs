use serde::Serialize;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
#[serde(rename_all = "lowercase")]
pub enum FeatureState {
    /// Not started yet, or the start failed and will be tried again.
    Starting,
    Running,
    /// Not set up: a setting is missing. The reason names the variable.
    Off,
    /// Kept off on purpose, in `OPENWEBUI_HUB_OFF`.
    Disabled,
}
