use std::collections::{BTreeMap, BTreeSet};

use open_webui::models::TerminalConnection;

use super::{Apply, Report};

/// The id of the connection setup makes. An agent's model names it as its terminal.
pub(super) const CONNECTION_ID: &str = "hub-terminal";

/// What the run found out about the Hub terminal, for the agent models.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub(super) enum Outcome {
    /// The connection is in place: an agent with `terminal: true` uses it, the others do not.
    On,
    /// No agent asks for the terminal, so no model uses it.
    Off,
    /// The run could not tell, so the models keep the terminal they have.
    Unknown,
}

/// One connection, `hub-terminal`, readable by the groups of the agents that have `terminal: true`.
/// With no such agent the connection is removed, which is how the terminal is turned off. The other
/// connections of the admin settings are kept.
pub(super) async fn apply(
    apply: &Apply<'_>,
    groups: &BTreeMap<String, String>,
    report: &mut Report,
) -> Outcome {
    let existing = match apply.client.terminal_servers().list().await {
        Ok(existing) => existing,
        Err(error) => {
            report.failed("terminal connection", error);
            return Outcome::Unknown;
        }
    };
    let old = existing
        .iter()
        .position(|connection| connection.id == CONNECTION_ID);

    let roles: BTreeSet<&str> = apply
        .file
        .agents
        .values()
        .filter(|agent| agent.terminal)
        .flat_map(|agent| agent.groups.iter().map(String::as_str))
        .collect();
    if roles.is_empty() {
        let Some(old) = old else {
            return Outcome::Off;
        };
        let mut all = existing;
        all.remove(old);
        return match apply.client.terminal_servers().set(all).await {
            Ok(()) => {
                tracing::info!("the terminal connection is removed: no agent has a terminal");
                Outcome::Off
            }
            Err(error) => {
                report.failed("terminal connection", error);
                Outcome::Unknown
            }
        };
    }

    let Some(terminal) = apply.terminal else {
        report.failed(
            "terminal connection",
            "OPENWEBUI_TERMINAL_API_KEY is not set, or OPENWEBUI_TERMINAL_ENABLED is not true, so an agent \
             with `terminal: true` has no terminal",
        );
        return Outcome::Unknown;
    };
    let Some(group_ids) = roles
        .iter()
        .map(|role| groups.get(*role))
        .collect::<Option<Vec<_>>>()
    else {
        report.failed(
            "terminal connection",
            "one of the groups of the agents with a terminal could not be made",
        );
        return Outcome::Unknown;
    };

    // What Open WebUI added to the saved connection stays; only what setup owns is set.
    let mut wanted = existing
        .get(old.unwrap_or(usize::MAX))
        .cloned()
        .unwrap_or_else(|| TerminalConnection::bearer(CONNECTION_ID, "", "", terminal.key.clone()));
    wanted.id = CONNECTION_ID.to_owned();
    wanted.name = "Hub terminal".to_owned();
    wanted.enabled = Some(true);
    wanted.url.clone_from(&terminal.url);
    wanted.key = terminal.key.clone();
    wanted.auth_type = Some("bearer".to_owned());
    wanted.config.access_grants.clear();
    for group_id in group_ids {
        wanted.grant_read(group_id.as_str());
    }

    let mut all = existing.clone();
    match old {
        Some(old) => all[old] = wanted,
        None => all.push(wanted),
    }
    if all.len() == existing.len() && all.iter().all(|connection| existing.contains(connection)) {
        tracing::info!("the terminal connection is as the file says");
        return Outcome::On;
    }
    match apply.client.terminal_servers().set(all).await {
        Ok(()) => {
            tracing::info!("the terminal connection is saved");
            Outcome::On
        }
        Err(error) => {
            report.failed("terminal connection", error);
            Outcome::Unknown
        }
    }
}
