use super::{Apply, Report};

pub(super) async fn apply(apply: &Apply<'_>, report: &mut Report) {
    match apply.client.models().list().await {
        Ok(models) => tracing::info!("Open WebUI lists {} models", models.len()),
        Err(error) => report.failed("model list", error),
    }
}
