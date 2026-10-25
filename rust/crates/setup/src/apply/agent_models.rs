use std::collections::BTreeMap;

use open_webui::models::{ModelCapabilities, ModelSpec};

use super::connections::connection_id;
use super::{Apply, Report};

/// One model for each agent: its prompt, the base model, the groups that may use it, and the
/// tools it has.
pub(super) async fn apply(
    apply: &Apply<'_>,
    groups: &BTreeMap<String, String>,
    report: &mut Report,
) {
    for (agent_name, agent) in &apply.file.agents {
        let item = format!("model {}", agent.model);
        let prompt = match apply.file.prompt(agent) {
            Ok(prompt) => prompt,
            Err(error) => {
                report.failed(item, error);
                continue;
            }
        };
        let Some(read_group_ids) = agent
            .groups
            .iter()
            .map(|role| groups.get(role).cloned())
            .collect::<Option<Vec<_>>>()
        else {
            report.failed(item, "one of its groups could not be made");
            continue;
        };
        if let Some(missing) = agent
            .python_tools
            .iter()
            .find(|id| apply.python.tool(id).is_none())
        {
            report.failed(item, format!("the Python tool {missing} has no file"));
            continue;
        }

        let mut tool_ids: Vec<String> = agent
            .tools
            .keys()
            .map(|server| format!("server:mcp:{}", connection_id(server, agent_name)))
            .collect();
        tool_ids.extend(agent.python_tools.iter().cloned());

        let spec = ModelSpec {
            id: agent.model.clone(),
            name: agent.name.clone(),
            base_model_id: Some(apply.file.base_model.clone()),
            system_prompt: Some(prompt),
            tool_ids,
            profile_image_url: apply.logo.map(|logo| logo.data_uri().to_owned()),
            read_group_ids,
            // The model calls its tools itself. Files are not put into the prompt: it reads
            // them with grep tools, which Open WebUI offers while uploads stay on.
            function_calling: Some("native".to_owned()),
            capabilities: Some(ModelCapabilities {
                file_context: Some(false),
                citations: Some(false),
                file_upload: Some(true),
                ..ModelCapabilities::default()
            }),
            compact_token_threshold: agent.compact_token_threshold,
            ..ModelSpec::default()
        };
        match apply.client.models().upsert(&spec).await {
            Ok(()) => tracing::info!("{item} is ready"),
            Err(error) => report.failed(item, error),
        }
    }
}
