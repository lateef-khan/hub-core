use std::collections::BTreeSet;

use open_webui::models::{ModelSpec, fallback_agent_id, fallback_agent_prefix};

use super::agent_models::{Connections, reasoning_effort};
use super::{Apply, Report};
use crate::agents_file::Agent;

/// One hidden copy of `agent` for each of its fallback models: `spec` with its own id and name,
/// built on that model, and the effort in the form that model's connection takes. The phone asks
/// the copies in the order of the list, so the agent's prompt, tools and groups stay the same
/// whichever model answers.
///
/// A copy whose model has left the list is removed. Nothing is removed when the agent itself
/// could not be saved or the model records could not be read, since the saved copies may be the ones
/// the phone needs.
pub(super) async fn apply(
    apply: &Apply<'_>,
    agent: &Agent,
    spec: &ModelSpec,
    connections: &Result<Connections, String>,
    agent_made: bool,
    report: &mut Report,
) {
    let mut wanted = BTreeSet::new();
    for fallback in agent.fallback_models.iter().map(|model| model.trim()) {
        let id = fallback_agent_id(&agent.model, fallback);
        let item = format!("model {id}");
        wanted.insert(id.clone());

        let copy = ModelSpec {
            id,
            name: format!("{} (fallback {fallback})", agent.name),
            base_model_id: Some(fallback.to_owned()),
            hidden: true,
            reasoning_effort: reasoning_effort(agent.effort, fallback, connections, &item, report),
            ..spec.clone()
        };
        match apply.client.models().upsert(&copy).await {
            Ok(()) => tracing::info!("{item} is ready"),
            Err(error) => report.failed(item, error),
        }
    }

    if agent_made {
        remove_stale(apply, agent, &wanted, report).await;
    }
}

async fn remove_stale(
    apply: &Apply<'_>,
    agent: &Agent,
    wanted: &BTreeSet<String>,
    report: &mut Report,
) {
    let saved = match apply.client.models().record_ids().await {
        Ok(saved) => saved,
        Err(error) => {
            return report.failed(
                format!("fallback copies of {}", agent.model),
                format!("the model records could not be read, so old copies stay: {error}"),
            );
        }
    };

    let prefix = fallback_agent_prefix(&agent.model);
    for old in saved
        .iter()
        .filter(|id| id.starts_with(&prefix) && !wanted.contains(*id))
    {
        match apply.client.models().delete(old).await {
            Ok(()) => tracing::info!("model {old} is removed: its model left the list"),
            Err(error) => report.failed(format!("model {old}"), error),
        }
    }
}
