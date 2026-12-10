/// The model began calling a tool.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ToolStarted {
    pub name: String,
}
