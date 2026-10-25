use std::collections::BTreeMap;

use open_webui::models::ModelSpec;

use super::{Apply, Report};

/// The provider's model every agent is built on: hidden, and readable by every group.
pub(super) async fn apply(
    apply: &Apply<'_>,
    groups: &BTreeMap<String, String>,
    report: &mut Report,
) {
    let base = &apply.file.base_model;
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
