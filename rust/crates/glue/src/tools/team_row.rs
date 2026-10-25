use chatwoot::models::Team;
use serde::Serialize;

/// A team as `list_teams` shows it to the model, which picks one by its description.
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct TeamRow {
    pub id: u64,
    pub name: Option<String>,
    pub description: Option<String>,
}

impl From<Team> for TeamRow {
    fn from(team: Team) -> Self {
        Self {
            id: team.id,
            name: team.name,
            description: team.description,
        }
    }
}
