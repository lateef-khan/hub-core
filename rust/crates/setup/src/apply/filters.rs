use super::{Apply, Report};

/// Hub Core's filters, on for every model, and the company's, on for the agents that name them
/// (see the agent models).
pub(super) async fn apply(apply: &Apply<'_>, report: &mut Report) {
    let hub = apply.python.filters.iter().map(|filter| (filter, true));
    let company = apply
        .python
        .company_filters
        .iter()
        .map(|filter| (filter, false));
    for (filter, global) in hub.chain(company) {
        match apply
            .client
            .functions()
            .upsert_filter(&filter.id, &filter.code, global)
            .await
        {
            Ok(()) => tracing::info!("filter {} is on", filter.id),
            Err(error) => report.failed(format!("filter {}", filter.id), error),
        }
    }
}
