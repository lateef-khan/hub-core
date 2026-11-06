/// A tool the model called while it answered, and whether it came back.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ToolRun {
    pub name: String,
    /// False when the tool gave nothing back, or Open WebUI marked the call or its result as not
    /// completed.
    pub ok: bool,
}
