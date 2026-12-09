use schemars::JsonSchema;
use serde::Serialize;

/// A company phone number.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, JsonSchema)]
pub struct CompanyLine {
    /// In E.164, such as `+12025550101`.
    pub number: String,
    /// The name an admin gave the number, when it has one.
    pub name: Option<String>,
    /// The name of the dial plan, queue or person the number rings.
    pub rings: Option<String>,
}

impl CompanyLine {
    /// How a report names the line: its own name, else what it rings, with the number.
    pub fn label(&self) -> String {
        match self.name.as_ref().or(self.rings.as_ref()) {
            Some(name) => format!("{name} ({})", self.number),
            None => self.number.clone(),
        }
    }

    /// Whether `text` is this line's number, or its name or what it rings in any case.
    pub fn is_called(&self, text: &str) -> bool {
        let text = text.trim();
        self.number == text
            || [&self.name, &self.rings]
                .into_iter()
                .flatten()
                .any(|name| name.eq_ignore_ascii_case(text))
    }
}
