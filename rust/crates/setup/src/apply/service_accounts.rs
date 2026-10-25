use super::{Apply, Report};

pub(super) async fn apply(apply: &Apply<'_>, report: &mut Report) {
    for name in &apply.file.service_accounts {
        let item = format!("service account {name}");
        let key = async {
            let user = apply.client.users().upsert_service_account(name).await?;
            apply.client.auths().api_key(&user).await
        }
        .await;
        match key {
            Ok(key) => {
                tracing::info!("{item} has its API key");
                report.keys.push((key_name(name), key));
            }
            Err(error) => report.failed(item, error),
        }
    }
}

/// `glue` is `OPENWEBUI_GLUE_TOKEN`: the name the program of that name reads.
fn key_name(account: &str) -> String {
    let account: String = account
        .chars()
        .map(|c| {
            if c.is_ascii_alphanumeric() {
                c.to_ascii_uppercase()
            } else {
                '_'
            }
        })
        .collect();
    format!("OPENWEBUI_{account}_TOKEN")
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_key_is_named_after_the_account_for_the_program_that_reads_it() {
        assert_eq!(key_name("glue"), "OPENWEBUI_GLUE_TOKEN");
        assert_eq!(key_name("side-band"), "OPENWEBUI_SIDE_BAND_TOKEN");
    }
}
