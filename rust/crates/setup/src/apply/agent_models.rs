use std::collections::BTreeMap;

use open_webui::models::{
    BuiltinTool, ModelCapabilities, ModelInfo, ModelReasoningEffort, ModelSpec, ModelTerminal,
    OpenAiConnection,
};

use super::connections::connection_id;
use super::fallback_copies;
use super::terminal::{CONNECTION_ID, Outcome};
use super::utils::{api_type_of, system_prompt};
use super::{Apply, Report};
use crate::agents_file::{Agent, Effort};

/// One model for each agent: its prompt, its base model and reasoning effort, the groups that may
/// use it, and the tools it has. The effort is written in the form that the API of the base model's
/// connection takes. Its pinned parts are added to its prompt. An agent with skills has Open WebUI's
/// skills tool on and one without has it off. An agent with `terminal: true` opens the Hub
/// terminal in its chats.
pub(super) async fn apply(
    apply: &Apply<'_>,
    groups: &BTreeMap<String, String>,
    terminal: Outcome,
    report: &mut Report,
) {
    // The connections are only read when an agent has an effort to write.
    let connections = if apply
        .file
        .agents
        .values()
        .any(|agent| agent.effort.is_some())
    {
        read_connections(apply).await
    } else {
        Ok((Vec::new(), Vec::new()))
    };
    for (agent_name, agent) in &apply.file.agents {
        let item = format!("model {}", agent.model);
        let Some((prompt, read_group_ids)) = prompt_and_groups(apply, agent, groups, &item, report)
        else {
            continue;
        };

        let mut tool_ids: Vec<String> = agent
            .tools
            .keys()
            .map(|server| format!("server:mcp:{}", connection_id(server, agent_name)))
            .collect();
        tool_ids.extend(agent.python_tools.iter().cloned());

        // Setup owns this param: an agent without an effort loses one setup set before.
        let reasoning_effort = reasoning_effort(
            agent.effort,
            apply.file.base_model_of(agent),
            &connections,
            &item,
            report,
        );

        let spec = ModelSpec {
            id: agent.model.clone(),
            name: agent.name.clone(),
            base_model_id: Some(apply.file.base_model_of(agent).to_owned()),
            system_prompt: Some(prompt),
            skills_tool: Some(!agent.skills.is_empty()),
            // An agent that sets `builtin_tools` keeps on only the tools it lists; one that does
            // not keeps Open WebUI's defaults.
            builtin_tools: agent
                .builtin_tools
                .as_ref()
                .map_or_else(Default::default, |kept| {
                    BuiltinTool::ALL
                        .into_iter()
                        .map(|tool| (tool, kept.contains(&tool)))
                        .collect()
                }),
            tool_ids,
            filter_ids: Some(agent.filters.clone()),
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
            serves: agent
                .serves
                .as_deref()
                .map(str::trim)
                .filter(|serves| !serves.is_empty())
                .map(str::to_owned),
            reasoning_effort,
            terminal: match terminal {
                Outcome::On if agent.terminal => ModelTerminal::Use(CONNECTION_ID.to_owned()),
                Outcome::On | Outcome::Off => ModelTerminal::Drop(CONNECTION_ID.to_owned()),
                Outcome::Unknown => ModelTerminal::Keep,
            },
            ..ModelSpec::default()
        };
        let agent_made = match apply.client.models().upsert(&spec).await {
            Ok(()) => {
                tracing::info!("{item} is ready");
                true
            }
            Err(error) => {
                report.failed(item, error);
                false
            }
        };

        fallback_copies::apply(apply, agent, &spec, &connections, agent_made, report).await;
    }
}

/// The agent's prompt with its pinned parts, and the ids of its groups. `None` once the report
/// says why its model cannot be built: its prompt, a pinned part, a group, a Python tool or a
/// filter is missing.
fn prompt_and_groups(
    apply: &Apply<'_>,
    agent: &Agent,
    groups: &BTreeMap<String, String>,
    item: &str,
    report: &mut Report,
) -> Option<(String, Vec<String>)> {
    let prompt = match apply.file.prompt(agent) {
        Ok(prompt) => prompt,
        Err(error) => {
            report.failed(item, error);
            return None;
        }
    };

    let mut parts = Vec::new();
    for name in &agent.pinned {
        match apply.skill_files.get(name) {
            Some(part) => parts.push(part.text.as_str()),
            None => {
                report.failed(
                    item,
                    format!("the pinned part {name} has no skill folder or doc with that id"),
                );
                return None;
            }
        }
    }
    let prompt = system_prompt(&prompt, &parts);

    let Some(read_group_ids) = agent
        .groups
        .iter()
        .map(|role| groups.get(role).cloned())
        .collect::<Option<Vec<_>>>()
    else {
        report.failed(item, "one of its groups could not be made");
        return None;
    };

    if let Some(missing) = agent
        .python_tools
        .iter()
        .find(|id| apply.python.tool(id).is_none())
    {
        report.failed(item, format!("the Python tool {missing} has no file"));
        return None;
    }

    if let Some(missing) = agent
        .filters
        .iter()
        .find(|id| apply.python.company_filter(id).is_none())
    {
        report.failed(
            item,
            format!("the filter {missing} has no file in the company's filters folder"),
        );
        return None;
    }

    Some((prompt, read_group_ids))
}

/// The effort in the form the API of `base_model`'s connection takes. When the connection cannot
/// be found the saved effort is left as it is, and the report says so.
pub(super) fn reasoning_effort(
    effort: Option<Effort>,
    base_model: &str,
    connections: &Result<Connections, String>,
    item: &str,
    report: &mut Report,
) -> ModelReasoningEffort {
    let Some(effort) = effort else {
        return ModelReasoningEffort::Clear;
    };

    let found = connections
        .as_ref()
        .map_err(Clone::clone)
        .and_then(|(models, connections)| api_type_of(base_model, models, connections));
    match found {
        Ok(api_type) => ModelReasoningEffort::Set {
            effort: effort.as_str().to_owned(),
            api_type,
        },
        Err(why) => {
            report.failed(
                item,
                format!("its reasoning effort is left as it is: {why}"),
            );
            ModelReasoningEffort::Keep
        }
    }
}

/// Open WebUI's model list and AI connections: together they say which API a base model uses.
pub(super) type Connections = (Vec<ModelInfo>, Vec<OpenAiConnection>);

async fn read_connections(apply: &Apply<'_>) -> Result<Connections, String> {
    let models = apply
        .client
        .models()
        .list()
        .await
        .map_err(|error| format!("the model list could not be read: {error}"))?;
    let connections = apply
        .client
        .openai_connections()
        .list()
        .await
        .map_err(|error| format!("the AI connections could not be read: {error}"))?;
    Ok((models, connections))
}
