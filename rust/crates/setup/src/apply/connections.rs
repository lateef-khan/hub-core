use std::collections::{BTreeMap, BTreeSet};

use open_webui::models::ToolServerConnection;

use crate::agents_file::agent_key_name;

use super::{Apply, Report};

/// The id of the connection of one agent to one server. It is also the part after
/// `server:mcp:` in the agent model's tool ids.
pub(super) fn connection_id(server: &str, agent: &str) -> String {
    format!("{server}-{agent}")
}

/// One connection for each agent for each server it names, filtered to the agent's tools and
/// readable by the agent's groups. Open WebUI has no tool list per model, so this filter is the
/// only per-agent tool limit.
///
/// The connections whose id is one of the file's server and agent pairs are replaced; others,
/// such as one made by hand, are kept. A connection that could not be built this run is kept as
/// it is saved, so a short failure does not take an agent's tools away.
pub(super) async fn apply(
    apply: &Apply<'_>,
    groups: &BTreeMap<String, String>,
    report: &mut Report,
) {
    let existing = match apply.client.tool_servers().list().await {
        Ok(existing) => existing,
        Err(error) => return report.failed("tool server connections", error),
    };

    let ours: BTreeSet<String> = apply
        .file
        .servers
        .keys()
        .flat_map(|server| {
            apply
                .file
                .agents
                .keys()
                .map(move |agent| connection_id(server, agent))
        })
        .collect();
    let mut left_as_saved = BTreeSet::new();
    let mut wanted = Vec::new();
    for (agent_name, agent) in &apply.file.agents {
        let Some(group_ids) = agent
            .groups
            .iter()
            .map(|role| groups.get(role))
            .collect::<Option<Vec<_>>>()
        else {
            report.failed(
                format!("tool connections of {agent_name}"),
                "one of its groups could not be made, so its saved connections are left as they are",
            );
            left_as_saved.extend(
                apply
                    .file
                    .servers
                    .keys()
                    .map(|server| connection_id(server, agent_name)),
            );
            continue;
        };

        for (server_id, tools) in &agent.tools {
            let id = connection_id(server_id, agent_name);
            let Some(mut connection) =
                new_connection(apply, &existing, &id, server_id, agent_name, report)
            else {
                left_as_saved.insert(id);
                continue;
            };

            connection.config.function_name_filter_list = tools.clone();
            for group_id in &group_ids {
                connection.grant_read(group_id.as_str());
            }
            wanted.push(connection);
        }
    }

    let kept = |connection: &&ToolServerConnection| {
        let id = &connection.info.id;
        !ours.contains(id) || left_as_saved.contains(id)
    };
    let mut all: Vec<_> = existing.iter().filter(kept).cloned().collect();
    all.extend(wanted);

    if all.len() == existing.len() && all.iter().all(|c| existing.contains(c)) {
        return tracing::info!("tool server connections are as the file says");
    }
    match apply.client.tool_servers().set(all).await {
        Ok(()) => tracing::info!("tool server connections are saved"),
        Err(error) => report.failed("tool server connections", error),
    }
}

/// The connection of one agent to one server with the server's headers, the agent's own headers
/// and what Open WebUI saved on it, or `None` when a secret a header needs is not set. Every
/// missing secret is reported, not only the first.
fn new_connection(
    apply: &Apply<'_>,
    existing: &[ToolServerConnection],
    id: &str,
    server_id: &str,
    agent_name: &str,
    report: &mut Report,
) -> Option<ToolServerConnection> {
    let server = &apply.file.servers[server_id];
    let mut connection = ToolServerConnection::mcp(
        id,
        format!("{server_id} {agent_name}"),
        format!("{server_id} tools of the {agent_name} agent"),
        &server.url,
    );
    let mut headers_ready = true;
    let own_headers = server
        .agent_headers
        .iter()
        .map(|(header, name)| (header, agent_key_name(name, agent_name)));
    let headers = server
        .headers
        .iter()
        .map(|(header, name)| (header, name.clone()))
        .chain(own_headers);

    for (header, secret_name) in headers {
        match apply.secrets.get(&secret_name) {
            Some(secret) => {
                connection.headers.insert(header.clone(), secret.clone());
            }
            None => {
                report.failed(id, format!("{secret_name} is not set"));
                headers_ready = false;
            }
        }
    }

    if let Some(old) = existing.iter().find(|old| old.info.id == id) {
        connection.extra = old.extra.clone();
        connection.info.extra = old.info.extra.clone();
        connection.config.extra = old.config.extra.clone();
    }

    headers_ready.then_some(connection)
}
