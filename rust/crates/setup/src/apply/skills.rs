use std::collections::BTreeMap;

use open_webui::models::SkillSpec;

use super::{Apply, Report};

/// The label setup puts on every skill it makes. A skill without it was made by a person, and
/// setup leaves it as it is.
pub(super) const MADE_BY_SETUP: &str = "hub-setup";

/// The skills the agents list to load on demand, each readable by the groups of the agents that
/// list it. A skill setup made earlier that no agent lists any more is deleted.
pub(super) async fn apply(
    apply: &Apply<'_>,
    groups: &BTreeMap<String, String>,
    report: &mut Report,
) {
    let wanted = apply.file.skill_roles();
    let saved = match apply.client.skills().list().await {
        Ok(saved) => saved,
        Err(error) => {
            report.failed("skills", error);
            return;
        }
    };

    for (id, roles) in &wanted {
        let item = format!("skill {id}");
        let Some(skill) = apply.skill_files.get(id) else {
            report.failed(
                item,
                "has no skill folder or doc with this id, in Hub Core's skills or the company's",
            );
            continue;
        };
        if skill.description.is_empty() {
            report.failed(
                item,
                "has no description in the head of its SKILL.md, and the model reads that to decide whether to load it",
            );
            continue;
        }
        if saved
            .iter()
            .any(|found| found.id == *id && !found.has_tag(MADE_BY_SETUP))
        {
            report.failed(item, "Open WebUI has a skill with this id that setup did not make, so setup leaves it as it is");
            continue;
        }
        let Some(mut read_group_ids) = roles
            .iter()
            .map(|role| groups.get(*role).cloned())
            .collect::<Option<Vec<_>>>()
        else {
            report.failed(item, "one of the groups that read it could not be made");
            continue;
        };
        read_group_ids.sort();
        let spec = SkillSpec {
            id: skill.id.clone(),
            name: skill.name.clone(),
            description: skill.description.clone(),
            files: skill.files.clone(),
            tags: vec![MADE_BY_SETUP.to_owned()],
            read_group_ids,
        };
        match apply.client.skills().upsert(&spec).await {
            Ok(()) => tracing::info!("{item} is ready"),
            Err(error) => report.failed(item, error),
        }
    }

    for old in saved
        .iter()
        .filter(|found| found.has_tag(MADE_BY_SETUP) && !wanted.contains_key(found.id.as_str()))
    {
        let item = format!("skill {}", old.id);
        match apply.client.skills().delete(&old.id).await {
            Ok(()) => tracing::info!("{item} is removed: no agent lists it"),
            Err(error) => report.failed(item, error),
        }
    }
}
