use std::collections::BTreeSet;

use open_webui::Users;
use open_webui::models::Group;

use super::{Apply, Report};

/// The group that lets the service accounts make API keys. Open WebUI lets a plain user make a key
/// only with the `features.api_keys` permission, and giving it to every user would let all staff
/// make keys.
const GROUP: &str = "Service accounts";

pub(super) async fn apply(apply: &Apply<'_>, report: &mut Report) {
    let group = match key_group(apply).await {
        Ok(group) => {
            tracing::info!("group {GROUP} may make API keys");
            Some(group)
        }
        Err(error) => {
            report.failed(format!("group {GROUP}"), error);
            None
        }
    };
    for name in &apply.file.service_accounts {
        let item = format!("service account {name}");
        let key = async {
            let user = apply.client.users().upsert_service_account(name).await?;
            if let Some(group) = &group
                && !user.group_ids.contains(&group.id)
            {
                apply
                    .client
                    .groups()
                    .add_users(group, std::slice::from_ref(&user.id))
                    .await?;
            }
            // The password a run wrote down is the account's: it is not set again.
            let stored = apply.secrets.get(&password_name(name));
            apply.client.auths().api_key(&user, stored).await
        }
        .await;
        match key {
            Ok(login) => {
                tracing::info!("{item} has its API key and password");
                report.keys.push((key_name(name), login.api_key));
                report.keys.push((password_name(name), login.password));
            }
            Err(error) => report.failed(item, error),
        }
    }
    remove_old(apply, report).await;
}

/// Takes out the accounts of programs the file no longer lists, such as the two accounts the one
/// `hub` account replaced. Only addresses on `service.local`, the domain this program gives its
/// own accounts, are looked at, so no person's account can go.
async fn remove_old(apply: &Apply<'_>, report: &mut Report) {
    let listed: BTreeSet<String> = apply
        .file
        .service_accounts
        .iter()
        .map(|name| Users::service_account_email(name))
        .collect();
    let existing = match apply.client.users().list_service_accounts().await {
        Ok(existing) => existing,
        Err(error) => return report.failed("old service accounts", error),
    };
    for user in existing
        .iter()
        .filter(|user| !listed.contains(&user.email.to_lowercase()))
    {
        let item = format!("old service account {}", user.email);
        match apply.client.users().delete(user).await {
            Ok(()) => tracing::info!("{item} was removed"),
            Err(error) => report.failed(item, error),
        }
    }
}

async fn key_group(apply: &Apply<'_>) -> Result<Group, open_webui::Error> {
    let groups = apply.client.groups();
    let group = groups.upsert(GROUP).await?;
    if group.permissions.features.api_keys {
        return Ok(group);
    }
    let mut permissions = group.permissions.clone();
    permissions.features.api_keys = true;
    groups.set_permissions(&group, &permissions).await
}

/// `hub` is `OPENWEBUI_HUB_TOKEN`: the name the program reads.
fn key_name(account: &str) -> String {
    format!("OPENWEBUI_{}_TOKEN", upper(account))
}

/// `hub` is `OPENWEBUI_HUB_PASSWORD`: the password the program signs its socket in with. Setup
/// reads it back from the environment, so a run keeps the password the last run made.
pub(crate) fn password_name(account: &str) -> String {
    format!("OPENWEBUI_{}_PASSWORD", upper(account))
}

fn upper(account: &str) -> String {
    account
        .chars()
        .map(|c| {
            if c.is_ascii_alphanumeric() {
                c.to_ascii_uppercase()
            } else {
                '_'
            }
        })
        .collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_key_is_named_after_the_account_for_the_program_that_reads_it() {
        assert_eq!(key_name("hub"), "OPENWEBUI_HUB_TOKEN");
        assert_eq!(key_name("side-band"), "OPENWEBUI_SIDE_BAND_TOKEN");
    }

    #[test]
    fn the_password_is_named_after_the_account_too() {
        assert_eq!(password_name("hub"), "OPENWEBUI_HUB_PASSWORD");
    }
}
