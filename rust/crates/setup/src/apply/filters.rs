use super::{Apply, Report};

/// Hub Core's filters, on for every model.
pub(super) async fn apply(apply: &Apply<'_>, report: &mut Report) {
    for filter in &apply.python.filters {
        match apply
            .client
            .functions()
            .upsert_filter(&filter.id, &filter.code, true)
            .await
        {
            Ok(()) => tracing::info!("filter {} is on", filter.id),
            Err(error) => report.failed(format!("filter {}", filter.id), error),
        }
    }
}
