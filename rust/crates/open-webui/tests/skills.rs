mod support;

use open_webui::models::{SkillFile, SkillSpec};
use serde_json::json;
use support::{client, fixture, json_reply};
use wiremock::matchers::{body_json, method, path, query_param};
use wiremock::{Mock, MockServer};

// The group and the skill are the ones in the recorded answers of Open WebUI v0.12.3.
const GROUP: &str = "d8a47d71-4aab-47b7-acf4-446334a3e884";
const VERSION: &str = "675f129b-f426-4096-b75d-5ef43f76096d";
const SKILL_MD: &str =
    "---\nname: VAT rules\ndescription: How VAT is worked out\n---\n\n# VAT\nUse 20 percent.\n";

fn spec() -> SkillSpec {
    SkillSpec {
        id: "vat-rules".into(),
        name: "VAT rules".into(),
        description: "How VAT is worked out".into(),
        // Not in path order: the SDK sends them in the order Open WebUI keeps.
        files: vec![
            SkillFile::text("scripts/calc.py", "print(1)\n"),
            SkillFile::text("SKILL.md", SKILL_MD),
        ],
        tags: vec!["hub-setup".into()],
        read_group_ids: vec![GROUP.into()],
    }
}

fn not_found() -> wiremock::ResponseTemplate {
    json_reply(
        404,
        r#"{"detail": "We could not find what you're looking for :/"}"#,
    )
}

async fn saved(server: &MockServer) {
    Mock::given(method("GET"))
        .and(path("/api/v1/skills/id/vat-rules"))
        .respond_with(json_reply(200, fixture("skill_detail")))
        .mount(server)
        .await;
    Mock::given(method("GET"))
        .and(path("/api/v1/skills/export"))
        .and(query_param("ids", "vat-rules"))
        .and(query_param("format", "json"))
        .respond_with(json_reply(200, fixture("skill_export")))
        .mount(server)
        .await;
}

#[tokio::test]
async fn the_list_gives_each_skill_with_its_labels_and_readers() {
    let server = MockServer::start().await;
    Mock::given(method("GET"))
        .and(path("/api/v1/skills/"))
        .respond_with(json_reply(200, fixture("skill_list")))
        .mount(&server)
        .await;

    let skills = client(&server).skills().list().await.unwrap();

    assert_eq!(skills.len(), 1);
    assert_eq!(skills[0].id, "vat-rules");
    assert!(skills[0].has_tag("hub-setup"));
    assert_eq!(skills[0].access_grants[0].principal_id, GROUP);
}

#[tokio::test]
async fn a_new_skill_is_created_with_its_files_labels_and_reader_groups() {
    let server = MockServer::start().await;
    Mock::given(method("GET"))
        .and(path("/api/v1/skills/id/vat-rules"))
        .respond_with(not_found())
        .mount(&server)
        .await;
    Mock::given(method("POST"))
        .and(path("/api/v1/skills/create"))
        .and(body_json(json!({
            "id": "vat-rules",
            "name": "VAT rules",
            "description": "How VAT is worked out",
            "files": [
                {"path": "SKILL.md", "content": SKILL_MD},
                {"path": "scripts/calc.py", "content": "print(1)\n"},
            ],
            "meta": {"tags": ["hub-setup"]},
            "is_active": true,
            "access_grants": [
                {"principal_type": "group", "principal_id": GROUP, "permission": "read"},
            ],
        })))
        .respond_with(json_reply(200, "{}"))
        .expect(1)
        .mount(&server)
        .await;

    client(&server).skills().upsert(&spec()).await.unwrap();
}

#[tokio::test]
async fn a_skill_that_is_as_asked_is_not_written() {
    let server = MockServer::start().await;
    saved(&server).await;

    client(&server).skills().upsert(&spec()).await.unwrap();

    let posts = server
        .received_requests()
        .await
        .unwrap()
        .iter()
        .filter(|request| request.method.as_str() == "POST")
        .count();
    assert_eq!(posts, 0);
}

#[tokio::test]
async fn a_skill_whose_file_changed_is_updated_against_the_version_that_was_read() {
    let server = MockServer::start().await;
    saved(&server).await;
    let mut changed = spec();
    changed.files[1] = SkillFile::text("SKILL.md", "---\nname: VAT rules\n---\n\nUse 21.\n");
    Mock::given(method("POST"))
        .and(path("/api/v1/skills/id/vat-rules/update"))
        .and(body_json(json!({
            "id": "vat-rules",
            "name": "VAT rules",
            "description": "How VAT is worked out",
            "files": [
                {"path": "SKILL.md", "content": "---\nname: VAT rules\n---\n\nUse 21.\n"},
                {"path": "scripts/calc.py", "content": "print(1)\n"},
            ],
            "meta": {"tags": ["hub-setup"]},
            "is_active": true,
            "access_grants": [
                {"principal_type": "group", "principal_id": GROUP, "permission": "read"},
            ],
            "expected_version_id": VERSION,
        })))
        .respond_with(json_reply(200, "{}"))
        .expect(1)
        .mount(&server)
        .await;

    client(&server).skills().upsert(&changed).await.unwrap();
}

#[tokio::test]
async fn a_skill_with_other_readers_is_updated() {
    let server = MockServer::start().await;
    saved(&server).await;
    let mut other = spec();
    other.read_group_ids = vec![GROUP.into(), "g2".into()];
    Mock::given(method("POST"))
        .and(path("/api/v1/skills/id/vat-rules/update"))
        .respond_with(json_reply(200, "{}"))
        .expect(1)
        .mount(&server)
        .await;
    // Open WebUI v0.13.0's update ignores `access_grants`; the readers have their own route.
    Mock::given(method("POST"))
        .and(path("/api/v1/skills/id/vat-rules/access/update"))
        .and(body_json(json!({
            "access_grants": [
                {"principal_type": "group", "principal_id": GROUP, "permission": "read"},
                {"principal_type": "group", "principal_id": "g2", "permission": "read"},
            ],
        })))
        .respond_with(json_reply(200, "{}"))
        .expect(1)
        .mount(&server)
        .await;

    client(&server).skills().upsert(&other).await.unwrap();
}

#[tokio::test]
async fn deleting_a_skill_asks_the_delete_route_of_that_skill() {
    let server = MockServer::start().await;
    Mock::given(method("DELETE"))
        .and(path("/api/v1/skills/id/vat-rules/delete"))
        .respond_with(json_reply(200, "true"))
        .expect(1)
        .mount(&server)
        .await;

    client(&server).skills().delete("vat-rules").await.unwrap();
}
