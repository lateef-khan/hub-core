/// What a run runs: an agent or a workflow. Agno's routes and scopes are named after it.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub(crate) enum Kind {
    Agent,
    Workflow,
}

impl Kind {
    /// The first segment of its routes.
    pub(crate) fn segment(self) -> &'static str {
        match self {
            Self::Agent => "agents",
            Self::Workflow => "workflows",
        }
    }

    /// The one scope that runs and cancels `id`, and nothing else.
    pub(crate) fn run_scope(self, id: &str) -> String {
        format!("{}:{id}:run", self.segment())
    }
}
