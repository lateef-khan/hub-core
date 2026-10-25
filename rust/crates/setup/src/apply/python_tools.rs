use std::collections::BTreeMap;

use super::{Apply, Report};

/// Hub Core's and the company's Python tools. A tool that no group may use is invisible to the
/// models, so each is granted to the groups of the agents that name it.
pub(super) async fn apply(
    apply: &Apply<'_>,
    groups: &BTreeMap<String, String>,
    report: &mut Report,
) {
    for tool in &apply.python.tools {
        let roles: std::collections::BTreeSet<_> = apply
            .file
            .agents
            .values()
            .filter(|agent| agent.python_tools.contains(&tool.id))
            .flat_map(|agent| agent.groups.iter())
            .collect();
        let functions = apply.client.functions();
        let saved = if roles.is_empty() {
            functions.upsert_tool(&tool.id, &tool.code).await
        } else {
            let Some(group_ids) = roles
                .iter()
                .map(|role| groups.get(*role).cloned())
                .collect::<Option<Vec<_>>>()
            else {
                report.failed(
                    format!("python tool {}", tool.id),
                    "one of the groups that use it could not be made",
                );
                continue;
            };
            functions
                .upsert_tool_for_groups(&tool.id, &tool.code, &group_ids)
                .await
        };
        match saved {
            Ok(()) => tracing::info!("python tool {} is ready", tool.id),
            Err(error) => report.failed(format!("python tool {}", tool.id), error),
        }
    }
}
