mod support;

use serde_json::{Value, json};
use support::{AGENTS, World, writes};

const VAT: &str =
    "---\nname: VAT rules\ndescription: How VAT is worked out\n---\n\n# VAT\nUse 20 percent.\n";
const TONE: &str = "---\nname: Tone\ndescription: How to sound\n---\n\n## Tone\nBe kind.\n";
const FACTS: &str = "---\nname: Facts\ndescription: Be exact\n---\n\n## Facts\nBe exact.\n";

/// `AGENTS` where staff may load `vat-rules`, guest may load it too, and both have `tone` pinned.
fn agents_with_skills() -> String {
    AGENTS
        .replace(
            "    prompt: prompts/guest.md\n    groups: [AI-Guest, Service accounts]\n",
            "    prompt: prompts/guest.md\n    groups: [AI-Guest, Service accounts]\n    skills: [vat-rules]\n    pinned: [tone, facts]\n",
        )
        .replace(
            "    prompt: prompts/staff.md\n    groups: [AI-Staff, AI-Admin]\n",
            "    prompt: prompts/staff.md\n    groups: [AI-Staff, AI-Admin]\n    skills: [vat-rules]\n    pinned: [facts]\n",
        )
}

async fn world() -> World {
    let mut world = World::with_agents(&agents_with_skills()).await;
    world.write_company_skill("vat-rules", VAT);
    world.write_company_skill("tone", TONE);
    world.write_hub_skill("facts", FACTS);
    world
}

fn group_ids(world: &World, names: &[&str]) -> Vec<String> {
    let groups = world.fake.groups();
    let mut ids: Vec<String> = names
        .iter()
        .map(|name| {
            groups.iter().find(|group| group["name"] == *name).unwrap()["id"]
                .as_str()
                .unwrap()
                .to_owned()
        })
        .collect();
    ids.sort();
    ids
}

fn readers(skill: &Value) -> Vec<String> {
    let mut ids: Vec<String> = skill["access_grants"]
        .as_array()
        .unwrap()
        .iter()
        .map(|grant| {
            assert_eq!(grant["principal_type"], "group");
            assert_eq!(grant["permission"], "read");
            grant["principal_id"].as_str().unwrap().to_owned()
        })
        .collect();
    ids.sort();
    ids
}

#[tokio::test]
async fn a_listed_skill_is_made_in_open_webui_and_read_by_the_groups_of_every_agent_that_lists_it()
{
    let world = world().await;

    let report = world.run().await;

    assert!(report.failures.is_empty(), "{:?}", report.failures);
    let skill = world.fake.skill("vat-rules").unwrap();
    assert_eq!(skill["name"], "VAT rules");
    assert_eq!(skill["description"], "How VAT is worked out");
    assert_eq!(
        skill["files"],
        json!([{"path": "SKILL.md", "content": VAT}])
    );
    assert_eq!(skill["meta"]["tags"], json!(["hub-setup"]));
    assert_eq!(
        readers(&skill),
        group_ids(
            &world,
            &["AI-Guest", "Service accounts", "AI-Staff", "AI-Admin"]
        )
    );
}

#[tokio::test]
async fn a_doc_in_a_nested_folder_is_made_in_open_webui_under_its_path_id() {
    let agents = agents_with_skills().replace("skills: [vat-rules]", "skills: [company-vat]");
    let mut world = World::with_agents(&agents).await;
    world.write_company_doc("company/vat.md", VAT);
    world.write_company_skill("tone", TONE);
    world.write_hub_skill("facts", FACTS);

    let report = world.run().await;

    assert!(report.failures.is_empty(), "{:?}", report.failures);
    let skill = world.fake.skill("company-vat").unwrap();
    assert_eq!(skill["name"], "VAT rules");
    assert_eq!(
        skill["files"],
        json!([{"path": "SKILL.md", "content": VAT}])
    );
}

#[tokio::test]
async fn a_second_run_changes_nothing() {
    let world = world().await;
    world.run().await;
    let after_first = world.requests().await;

    let report = world.run().await;

    assert!(report.failures.is_empty(), "{:?}", report.failures);
    let after_second = world.requests().await;
    assert_eq!(
        writes(&after_second[after_first.len()..]),
        Vec::<&(String, String)>::new()
    );
}

#[tokio::test]
async fn a_changed_skill_file_and_a_new_reader_are_written_to_the_skill() {
    let mut world = world().await;
    world.run().await;

    world.reload_agents(&agents_with_skills().replace(
        "    prompt: prompts/phone.md\n    groups: [AI-Guest, Service accounts]\n",
        "    prompt: prompts/phone.md\n    groups: [AI-Guest, Service accounts]\n    skills: [vat-rules]\n",
    ));
    world.write_company_skill("vat-rules", &VAT.replace("20 percent", "21 percent"));
    let report = world.run().await;

    assert!(report.failures.is_empty(), "{:?}", report.failures);
    let skill = world.fake.skill("vat-rules").unwrap();
    assert!(
        skill["files"][0]["content"]
            .as_str()
            .unwrap()
            .contains("21 percent")
    );
    assert_eq!(skill["version_id"], "v2");
}

#[tokio::test]
async fn a_skill_no_agent_lists_any_more_is_deleted_and_a_skill_made_by_hand_is_left_alone() {
    let mut world = world().await;
    world.run().await;
    world.fake.add_skill("by-hand", "By hand", &[]);

    world.reload_agents(AGENTS);
    let report = world.run().await;

    assert!(report.failures.is_empty(), "{:?}", report.failures);
    assert_eq!(world.fake.skill_ids(), ["by-hand"]);
}

#[tokio::test]
async fn a_skill_in_open_webui_that_setup_did_not_make_is_not_taken_over() {
    let world = world().await;
    world.fake.add_skill("vat-rules", "Old VAT", &[]);

    let report = world.run().await;

    assert_eq!(report.failures.len(), 1, "{:?}", report.failures);
    assert!(report.failures[0].starts_with("skill vat-rules:"));
    let skill = world.fake.skill("vat-rules").unwrap();
    assert_eq!(skill["name"], "Old VAT");
    assert_eq!(skill["version_id"], "v1");
}

#[tokio::test]
async fn a_listed_skill_with_no_folder_is_a_failed_item_and_the_rest_goes_on() {
    let mut world = world().await;
    world.reload_agents(
        &agents_with_skills().replace("skills: [vat-rules]", "skills: [vat-rules, missing]"),
    );

    let report = world.run().await;

    assert_eq!(report.failures.len(), 1, "{:?}", report.failures);
    assert!(report.failures[0].starts_with("skill missing:"));
    assert!(world.fake.skill("vat-rules").is_some());
}

#[tokio::test]
async fn a_listed_skill_with_no_description_is_a_failed_item() {
    let mut world = world().await;
    world.write_company_skill("vat-rules", "---\nname: VAT rules\n---\n\nUse 20.\n");

    let report = world.run().await;

    assert_eq!(report.failures.len(), 1, "{:?}", report.failures);
    assert!(report.failures[0].starts_with("skill vat-rules:"));
    assert!(world.fake.skill("vat-rules").is_none());
}

#[tokio::test]
async fn an_agent_with_skills_has_the_skills_tool_on_and_one_without_has_it_off() {
    let world = world().await;

    world.run().await;

    assert_eq!(
        world.fake.model("staff").unwrap()["meta"]["builtinTools"]["skills"],
        true
    );
    assert_eq!(
        world.fake.model("guest").unwrap()["meta"]["builtinTools"]["skills"],
        true
    );
    assert_eq!(
        world.fake.model("phone").unwrap()["meta"]["builtinTools"]["skills"],
        false
    );
}

#[tokio::test]
async fn pinned_parts_follow_the_prompt_in_the_order_listed_and_are_not_skills() {
    let world = world().await;

    world.run().await;

    assert_eq!(
        world.fake.model("guest").unwrap()["params"]["system"],
        "You are the guest agent.\n\n## Tone\nBe kind.\n\n## Facts\nBe exact.\n"
    );
    assert_eq!(
        world.fake.model("staff").unwrap()["params"]["system"],
        "You are the staff agent.\n\n## Facts\nBe exact.\n"
    );
    assert_eq!(
        world.fake.model("phone").unwrap()["params"]["system"],
        "You are the phone agent.\n"
    );
    assert_eq!(world.fake.skill_ids(), ["vat-rules"]);
}

#[tokio::test]
async fn an_agent_whose_pinned_part_has_no_folder_is_a_failed_item_and_gets_no_new_prompt() {
    let mut world = world().await;
    world.reload_agents(
        &agents_with_skills().replace("pinned: [facts]", "pinned: [facts, missing]"),
    );

    let report = world.run().await;

    assert_eq!(report.failures.len(), 1, "{:?}", report.failures);
    assert!(report.failures[0].starts_with("model staff:"));
    assert!(world.fake.model("staff").is_none());
    assert!(world.fake.model("guest").is_some());
}
