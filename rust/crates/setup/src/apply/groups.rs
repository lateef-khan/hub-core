use std::collections::BTreeMap;

use super::{Apply, Report};

/// One group for each role. Returns the group ids by role.
pub(super) async fn apply(apply: &Apply<'_>, report: &mut Report) -> BTreeMap<String, String> {
    let mut ids = BTreeMap::new();
    for role in apply.file.roles() {
        match apply.client.groups().upsert(role).await {
            Ok(group) => {
                tracing::info!("group {role} is ready");
                ids.insert(role.to_owned(), group.id);
            }
            Err(error) => report.failed(format!("group {role}"), error),
        }
    }
    ids
}
