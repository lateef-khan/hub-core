use std::collections::BTreeMap;

use open_webui::models::ModelSpec;

use super::{Apply, Report};

/// Each provider model an agent is built on (the file's `base_model` and the ones agents name):
/// hidden, and readable by every group.
///
/// The record is written whole, so a write while a group is missing would take that group's
/// grant away; then the saved record is left as it is.
pub(super) async fn apply(
    apply: &Apply<'_>,
    groups: &BTreeMap<String, String>,
    report: &mut Report,
) {
    let group_missing = apply
        .file
        .roles()
        .iter()
        .any(|role| !groups.contains_key(*role));
    for base in apply.file.base_models() {
        if group_missing {
            report.failed(
                format!("base model {base}"),
                "a group could not be made, so the saved base model is left as it is",
            );
            continue;
        }
        let spec = ModelSpec {
            id: base.to_owned(),
            name: base.to_owned(),
            hidden: true,
            read_group_ids: groups.values().cloned().collect(),
            ..ModelSpec::default()
        };
        match apply.client.models().upsert(&spec).await {
            Ok(()) => tracing::info!("base model {base} is ready"),
            Err(error) => report.failed(format!("base model {base}"), error),
        }
    }
}
