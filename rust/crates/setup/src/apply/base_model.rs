use std::collections::BTreeMap;

use open_webui::models::ModelSpec;

use super::{Apply, Report};

/// The provider's model every agent is built on: hidden, and readable by every group.
///
/// The record is written whole, so a write while a group is missing would take that group's
/// grant away; then the saved record is left as it is.
pub(super) async fn apply(
    apply: &Apply<'_>,
    groups: &BTreeMap<String, String>,
    report: &mut Report,
) {
    let base = &apply.file.base_model;
    if apply
        .file
        .roles()
        .iter()
        .any(|role| !groups.contains_key(*role))
    {
        return report.failed(
            format!("base model {base}"),
            "a group could not be made, so the saved base model is left as it is",
        );
    }
    let spec = ModelSpec {
        id: base.clone(),
        name: base.clone(),
        hidden: true,
        read_group_ids: groups.values().cloned().collect(),
        ..ModelSpec::default()
    };
    match apply.client.models().upsert(&spec).await {
        Ok(()) => tracing::info!("base model {base} is ready"),
        Err(error) => report.failed(format!("base model {base}"), error),
    }
}
