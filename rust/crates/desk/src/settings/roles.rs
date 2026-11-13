use serde::Deserialize;

/// The ERPNext roles that give access to Chatwoot: a user who holds any one of them may come in.
///
/// Read from a comma-separated list. Spaces around a name and empty items are dropped. A list
/// with no name lets nobody in.
#[derive(Debug, Clone, Deserialize)]
#[serde(from = "String")]
pub struct Roles(Vec<String>);

impl From<String> for Roles {
    fn from(list: String) -> Self {
        Self(
            list.split(',')
                .map(str::trim)
                .filter(|name| !name.is_empty())
                .map(str::to_owned)
                .collect(),
        )
    }
}

impl Roles {
    /// Whether a user who holds `held` may use Chatwoot.
    pub fn allows(&self, held: &[String]) -> bool {
        held.iter().any(|role| self.0.contains(role))
    }
}
