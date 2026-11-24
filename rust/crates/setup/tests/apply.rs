mod support;

use secrecy::ExposeSecret;
use serde_json::{Value, json};
use support::{World, names, writes};

fn grant_ids(record: &Value) -> Vec<String> {
    let mut ids: Vec<_> = record["access_grants"]
        .as_array()
        .unwrap()
        .iter()
        .map(|grant| grant["principal_id"].as_str().unwrap().to_owned())
        .collect();
    ids.sort();
    ids
}

#[tokio::test]
async fn a_second_run_changes_nothing() {
    let world = World::new().await;
    world.run().await;
    let after_first = world.requests().await;

    let report = world.run().await;

    assert!(report.failures.is_empty(), "{:?}", report.failures);
    let after_second = world.requests().await;
    let second_run = &after_second[after_first.len()..];
    assert_eq!(writes(second_run), Vec::<&(String, String)>::new());
}

#[tokio::test]
async fn a_connection_for_each_agent_and_server_carries_that_agents_tools() {
    let world = World::new().await;

    world.run().await;

    let connections = world.fake.connections();
    let mut ids = names(
        &connections
            .iter()
            .map(|c| c["info"].clone())
            .collect::<Vec<_>>(),
        "id",
    );
    ids.sort();
    assert_eq!(
        ids,
        [
            "dab-guest",
            "dab-phone",
            "dab-staff",
            "kb-guest",
            "kb-phone",
            "kb-staff"
        ]
    );
    let staff = connections
        .iter()
        .find(|c| c["info"]["id"] == "dab-staff")
        .unwrap();
    assert_eq!(
        staff["config"]["function_name_filter_list"],
        "find_model,search_parts,check_unit,dealer_prices,get_unit,find_units,get_service_history_by_sn,get_work_orders,get_invoice_full"
    );
    assert_eq!(staff["headers"]["CF-Access-Client-Id"], "id-value");
    assert_eq!(staff["url"], "https://dab.example.test/mcp");
    let guest = connections
        .iter()
        .find(|c| c["info"]["id"] == "dab-guest")
        .unwrap();
    assert_eq!(
        guest["config"]["function_name_filter_list"],
        "find_model,search_parts,check_unit,my_unit"
    );
}

/// `AGENTS` with an ERP server on which each agent signs in with its own key.
fn agents_with_erp() -> String {
    support::AGENTS
        .replace(
            "  kb:\n    url: http://kb:8791/mcp\n",
            "  kb:\n    url: http://kb:8791/mcp\n  erp:\n    url: http://erpnext:8080/api/v2/mcp\n    agent_headers: { Authorization: ERPNEXT_AGENT_AUTH }\n",
        )
        .replace("      kb: [search]\n", "      kb: [search]\n      erp: [get_document]\n")
}

async fn world_with_erp_keys() -> World {
    let mut world = World::with_agents(&agents_with_erp()).await;
    for (name, value) in [
        ("ERPNEXT_AGENT_AUTH_GUEST", "token guest-key:guest-secret"),
        ("ERPNEXT_AGENT_AUTH_PHONE", "token phone-key:phone-secret"),
        ("ERPNEXT_AGENT_AUTH_STAFF", "token staff-key:staff-secret"),
    ] {
        world.set_secret(name, value);
    }
    world
}

fn erp_connection(world: &World, agent: &str) -> Value {
    world
        .fake
        .connections()
        .into_iter()
        .find(|c| c["info"]["id"] == format!("erp-{agent}"))
        .unwrap()
}

#[tokio::test]
async fn each_agents_connection_to_a_server_with_agent_headers_sends_that_agents_own_key() {
    let world = world_with_erp_keys().await;

    let report = world.run().await;

    assert!(report.failures.is_empty(), "{:?}", report.failures);
    assert_eq!(
        erp_connection(&world, "guest")["headers"]["Authorization"],
        "token guest-key:guest-secret"
    );
    assert_eq!(
        erp_connection(&world, "staff")["headers"]["Authorization"],
        "token staff-key:staff-secret"
    );
    assert_eq!(
        erp_connection(&world, "staff")["url"],
        "http://erpnext:8080/api/v2/mcp"
    );
}

#[tokio::test]
async fn an_agent_whose_own_key_is_not_set_keeps_its_saved_connection_and_the_others_are_applied() {
    let mut world = world_with_erp_keys().await;
    world.run().await;
    let staff_before = erp_connection(&world, "staff");
    world.forget_secret("ERPNEXT_AGENT_AUTH_STAFF");
    world.set_secret("ERPNEXT_AGENT_AUTH_GUEST", "token new-key:new-secret");

    let report = world.run().await;

    assert_eq!(
        report.failures,
        ["erp-staff: ERPNEXT_AGENT_AUTH_STAFF is not set"]
    );
    assert_eq!(erp_connection(&world, "staff"), staff_before);
    assert_eq!(
        erp_connection(&world, "guest")["headers"]["Authorization"],
        "token new-key:new-secret"
    );
}

#[tokio::test]
async fn the_base_model_is_hidden_and_granted_to_every_agent_group() {
    let world = World::new().await;

    world.run().await;

    let groups = world.fake.groups();
    let mut group_names = names(&groups, "name");
    group_names.sort();
    assert_eq!(
        group_names,
        ["AI-Admin", "AI-Guest", "AI-Staff", "Service accounts"]
    );
    let base = world.fake.model("gpt-6-luna").unwrap();
    assert_eq!(base["meta"]["hidden"], true);
    let mut every_group = names(&groups, "id");
    every_group.sort();
    assert_eq!(grant_ids(&base), every_group);
}

#[tokio::test]
async fn an_agent_model_has_its_prompt_its_tools_and_its_groups() {
    let world = World::new().await;

    world.run().await;

    let staff = world.fake.model("staff").unwrap();
    assert_eq!(staff["base_model_id"], "gpt-6-luna");
    assert_eq!(staff["params"]["system"], "You are the staff agent.\n");
    assert_eq!(
        staff["meta"]["toolIds"],
        json!(["server:mcp:dab-staff", "server:mcp:kb-staff"])
    );
    let groups = world.fake.groups();
    let id_of = |name: &str| {
        groups.iter().find(|g| g["name"] == name).unwrap()["id"]
            .as_str()
            .unwrap()
            .to_owned()
    };
    let mut staff_groups = vec![id_of("AI-Staff"), id_of("AI-Admin")];
    staff_groups.sort();
    assert_eq!(grant_ids(&staff), staff_groups);
    let phone = world.fake.model("phone").unwrap();
    assert_eq!(
        phone["meta"]["toolIds"],
        json!(["server:mcp:dab-phone", "server:mcp:kb-phone", "phone_call"])
    );
}

#[tokio::test]
async fn a_python_tool_is_granted_to_the_groups_of_the_agents_that_name_it_and_the_filter_is_global()
 {
    let world = World::new().await;

    world.run().await;

    // The service accounts are in the guest agents' groups, and a user may only use a tool it
    // has a read grant on.
    let mut expected = vec![id_of(&world, "AI-Guest"), id_of(&world, "Service accounts")];
    expected.sort();
    let tool = world.fake.tool("phone_call").unwrap();
    assert_eq!(grant_ids(&tool), expected);
    let filter = world.fake.function("model_tools").unwrap();
    assert_eq!(
        (filter["is_active"].clone(), filter["is_global"].clone()),
        (json!(true), json!(true))
    );
}

// The doc router (hub/open-webui/filters/doc_router.py) reads `meta.serves` of the model it runs for,
// and routes only an agent that has it.
#[tokio::test]
async fn who_an_agent_serves_is_saved_on_its_model_and_its_fallback_copies() {
    let agents = support::AGENTS
        .replace(
            "python_tools: [phone_call]",
            "python_tools: [phone_call]\n    serves: callers on the phone\n    fallback_models: [gpt-6-sol]",
        );
    let world = World::with_agents(&agents).await;

    let report = world.run().await;

    assert!(report.failures.is_empty(), "{:?}", report.failures);
    assert_eq!(
        world.fake.model("phone").unwrap()["meta"]["serves"],
        "callers on the phone"
    );
    assert_eq!(
        world.fake.model("phone-fallback-gpt-6-sol").unwrap()["meta"]["serves"],
        "callers on the phone"
    );
    assert!(world.fake.model("guest").unwrap()["meta"]["serves"].is_null());
}

/// The agents of `AGENTS`, with the phone agent naming these company filters.
fn agents_with_phone_filters(filters: &str) -> String {
    support::AGENTS.replace(
        "python_tools: [phone_call]",
        &format!("python_tools: [phone_call]\n    filters: {filters}"),
    )
}

#[tokio::test]
async fn a_company_filter_runs_for_the_agent_that_names_it_and_for_no_other() {
    let mut world = World::with_agents(&agents_with_phone_filters("[caller_hint]")).await;
    world.write_company_filter(
        "caller_hint",
        "\"\"\"\ntitle: Caller hint\n\"\"\"\nclass Filter: pass\n",
    );

    let report = world.run().await;

    assert!(report.failures.is_empty(), "{:?}", report.failures);
    let filter = world.fake.function("caller_hint").unwrap();
    assert_eq!(
        (filter["is_active"].clone(), filter["is_global"].clone()),
        (json!(true), json!(false))
    );
    assert_eq!(
        world.fake.model("phone").unwrap()["meta"]["filterIds"],
        json!(["caller_hint"])
    );
    for other in ["guest", "staff"] {
        let meta = &world.fake.model(other).unwrap()["meta"];
        assert!(
            meta["filterIds"].is_null() || meta["filterIds"] == json!([]),
            "{other}: {meta}"
        );
    }
}

#[tokio::test]
async fn a_second_run_with_a_company_filter_changes_nothing() {
    let mut world = World::with_agents(&agents_with_phone_filters("[caller_hint]")).await;
    world.write_company_filter("caller_hint", "class Filter: pass\n");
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
async fn an_agent_that_names_a_filter_with_no_file_is_a_failed_item_and_the_rest_is_applied() {
    let world = World::with_agents(&agents_with_phone_filters("[caller_hint]")).await;

    let report = world.run().await;

    assert_eq!(report.failures.len(), 1, "{:?}", report.failures);
    assert!(
        report.failures[0].starts_with("model phone: ")
            && report.failures[0].contains("caller_hint"),
        "{:?}",
        report.failures
    );
    assert!(world.fake.model("phone").is_none());
    assert!(world.fake.model("staff").is_some());
}

#[tokio::test]
async fn removing_a_filter_from_an_agent_detaches_it() {
    let mut world = World::with_agents(&agents_with_phone_filters("[caller_hint]")).await;
    world.write_company_filter("caller_hint", "class Filter: pass\n");
    world.run().await;

    world.reload_agents(support::AGENTS);
    let report = world.run().await;

    assert!(report.failures.is_empty(), "{:?}", report.failures);
    assert_eq!(
        world.fake.model("phone").unwrap()["meta"]["filterIds"],
        json!([])
    );
}

#[tokio::test]
async fn the_key_of_each_service_account_is_reported_under_the_name_its_program_reads() {
    let world = World::new().await;

    let report = world.run().await;

    let names: Vec<_> = report.keys.iter().map(|(name, _)| name.as_str()).collect();
    assert_eq!(names, ["OPENWEBUI_HUB_TOKEN", "OPENWEBUI_HUB_PASSWORD"]);
    assert!(report.keys[0].1.expose_secret().starts_with("sk-"));
    assert!(!report.keys[1].1.expose_secret().is_empty());
}

// The program signs its socket in with the account's password. A new password would end that
// sign-in, so a password an earlier run wrote down is kept: it is reported again, not replaced.
#[tokio::test]
async fn a_password_from_an_earlier_run_is_kept_and_reported_again() {
    let mut world = World::new().await;
    world.store_password("OPENWEBUI_HUB_PASSWORD", "from-the-last-run");

    let report = world.run().await;

    let password = report
        .keys
        .iter()
        .find(|(name, _)| name == "OPENWEBUI_HUB_PASSWORD")
        .unwrap();
    assert_eq!(password.1.expose_secret(), "from-the-last-run");
    let updates: Vec<_> = world
        .requests()
        .await
        .into_iter()
        .filter(|(method, path)| method == "POST" && path.starts_with("/api/v1/users/"))
        .collect();
    assert_eq!(updates, Vec::<(String, String)>::new());
}

#[tokio::test]
async fn an_item_that_fails_is_logged_and_the_rest_is_applied() {
    let world = World::new().await;
    world.fake.refuse_posts_to("/api/v1/tools/create");

    let report = world.run().await;

    assert_eq!(report.failures.len(), 2, "{:?}", report.failures);
    assert!(
        report
            .failures
            .iter()
            .all(|line| line.starts_with("python tool "))
    );
    assert!(world.fake.model("staff").is_some());
    assert!(world.fake.function("model_tools").is_some());
    assert_eq!(world.fake.connections().len(), 6);
}

#[tokio::test]
async fn a_group_that_fails_leaves_the_saved_connections_and_base_model_grants_as_they_are() {
    let world = World::new().await;
    world.run().await;
    let connections_before = world.fake.connections();
    let base_before = world.fake.model("gpt-6-luna").unwrap();
    world.fake.refuse_group("AI-Admin");

    let report = world.run().await;

    let failed: Vec<_> = report
        .failures
        .iter()
        .map(|line| line.split(':').next().unwrap())
        .collect();
    for item in [
        "group AI-Admin",
        "base model gpt-6-luna",
        "tool connections of staff",
    ] {
        assert!(failed.contains(&item), "{:?}", report.failures);
    }
    let mut connections_after = world.fake.connections();
    let mut connections_before = connections_before;
    let by_id = |c: &Value| c["info"]["id"].as_str().unwrap().to_owned();
    connections_after.sort_by_key(by_id);
    connections_before.sort_by_key(by_id);
    assert_eq!(connections_after, connections_before);
    assert_eq!(
        grant_ids(&world.fake.model("gpt-6-luna").unwrap()),
        grant_ids(&base_before)
    );
}

#[tokio::test]
async fn a_server_secret_that_is_not_set_leaves_that_servers_saved_connections_as_they_are() {
    let mut world = World::new().await;
    world.run().await;
    let by_id = |c: &Value| c["info"]["id"].as_str().unwrap().to_owned();
    let mut before = world.fake.connections();
    before.sort_by_key(by_id);
    world.forget_secret("CF_ACCESS_CLIENT_SECRET");

    let report = world.run().await;

    let mut failures = report.failures;
    failures.sort();
    assert_eq!(
        failures,
        [
            "dab-guest: CF_ACCESS_CLIENT_SECRET is not set",
            "dab-phone: CF_ACCESS_CLIENT_SECRET is not set",
            "dab-staff: CF_ACCESS_CLIENT_SECRET is not set",
        ]
    );
    let mut after = world.fake.connections();
    after.sort_by_key(by_id);
    assert_eq!(after, before);
}

#[tokio::test]
async fn an_agent_that_names_a_python_tool_with_no_file_is_a_failed_item_and_the_rest_is_applied() {
    let world = World::with_agents(&support::AGENTS.replace(
        "python_tools: [phone_call]",
        "python_tools: [phone_call, fax]",
    ))
    .await;

    let report = world.run().await;

    assert_eq!(
        report.failures,
        ["model phone: the Python tool fax has no file"]
    );
    assert!(world.fake.model("phone").is_none());
    assert!(world.fake.model("staff").is_some());
}

#[tokio::test]
async fn an_agent_whose_prompt_file_cannot_be_read_is_a_failed_item_and_the_rest_is_applied() {
    let world =
        World::with_agents(&support::AGENTS.replace("prompts/phone.md", "prompts/gone.md")).await;

    let report = world.run().await;

    assert_eq!(report.failures.len(), 1, "{:?}", report.failures);
    assert!(
        report.failures[0].starts_with("model phone: ") && report.failures[0].contains("gone.md"),
        "{:?}",
        report.failures
    );
    assert!(world.fake.model("phone").is_none());
    assert!(world.fake.model("staff").is_some());
}

#[tokio::test]
async fn a_connection_made_by_hand_whose_id_starts_with_a_server_is_kept() {
    let world = World::new().await;
    world.run().await;
    let mut by_hand = world
        .fake
        .connections()
        .into_iter()
        .find(|c| c["info"]["id"] == "dab-guest")
        .unwrap();
    by_hand["info"]["id"] = json!("dab-crm");
    world.fake.add_connection(by_hand.clone());

    let report = world.run().await;

    assert!(report.failures.is_empty(), "{:?}", report.failures);
    let connections = world.fake.connections();
    assert_eq!(connections.len(), 7);
    assert!(connections.contains(&by_hand));
}

#[tokio::test]
async fn a_saved_connection_keeps_unknown_keys_in_info_and_config() {
    let world = World::new().await;
    world.run().await;
    let mut saved = world
        .fake
        .connections()
        .into_iter()
        .find(|c| c["info"]["id"] == "dab-guest")
        .unwrap();
    saved["info"]["oauth_client_info"] = json!("kept-info");
    saved["config"]["spec_type"] = json!("url");
    world.fake.set_connection(saved);

    let report = world.run().await;

    assert!(report.failures.is_empty(), "{:?}", report.failures);
    let after = world
        .fake
        .connections()
        .into_iter()
        .find(|c| c["info"]["id"] == "dab-guest")
        .unwrap();
    assert_eq!(after["info"]["oauth_client_info"], "kept-info");
    assert_eq!(after["config"]["spec_type"], "url");
}

#[tokio::test]
async fn the_model_list_is_read_last_so_the_cache_holds_the_changes() {
    let world = World::new().await;

    world.run().await;

    let requests = world.requests().await;
    let last_write = requests
        .iter()
        .rposition(|(method, path)| method == "POST" && !path.starts_with("/api/v1/auths"))
        .unwrap();
    let list = requests
        .iter()
        .rposition(|(_, path)| path == "/api/models")
        .unwrap();
    assert!(
        last_write < list,
        "a write came after the model list was read"
    );
}

// The 8 PNG signature bytes and "abc" give this URI (base64 worked out by hand).
const PNG: &[u8] = b"\x89PNG\r\n\x1a\nabc";
const PNG_URI: &str = "data:image/png;base64,iVBORw0KGgphYmM=";

#[tokio::test]
async fn every_agent_model_gets_the_brand_logo_as_its_picture() {
    let mut world = World::new().await;
    world.set_logo(PNG);

    world.run().await;

    for agent in ["guest", "phone", "staff"] {
        let model = world.fake.model(agent).unwrap();
        assert_eq!(model["meta"]["profile_image_url"], PNG_URI, "{agent}");
    }
}

#[tokio::test]
async fn a_second_run_with_the_same_logo_writes_nothing() {
    let mut world = World::new().await;
    world.set_logo(PNG);
    world.run().await;
    let after_first = world.requests().await;

    world.run().await;

    let after_second = world.requests().await;
    assert_eq!(
        writes(&after_second[after_first.len()..]),
        Vec::<&(String, String)>::new()
    );
}

#[tokio::test]
async fn a_changed_logo_updates_the_pictures_on_the_next_run() {
    let mut world = World::new().await;
    world.set_logo(PNG);
    world.run().await;

    // The JPEG signature and "xyz": base64 "/9j/eHl6".
    world.set_logo(b"\xff\xd8\xffxyz");
    world.run().await;

    let model = world.fake.model("staff").unwrap();
    assert_eq!(
        model["meta"]["profile_image_url"],
        "data:image/jpeg;base64,/9j/eHl6"
    );
}

fn id_of(world: &World, group: &str) -> String {
    world
        .fake
        .groups()
        .iter()
        .find(|g| g["name"] == group)
        .unwrap()["id"]
        .as_str()
        .unwrap()
        .to_owned()
}

#[tokio::test]
async fn the_hub_account_may_use_the_guest_and_phone_models_and_their_base_model() {
    let world = World::new().await;

    world.run().await;

    // Open WebUI answers "Model not found" to a user with no read grant on the model and on every
    // model it is built on, so the account is in a group that all three grant.
    let service_accounts = id_of(&world, "Service accounts");
    let hub = world
        .fake
        .users()
        .into_iter()
        .find(|user| user["email"] == "hub@service.local")
        .unwrap();
    assert_eq!(
        world.fake.members_of(&service_accounts),
        [hub["id"].as_str().unwrap()]
    );
    for model in ["guest", "phone", "gpt-6-luna"] {
        let record = world.fake.model(model).unwrap();
        assert!(
            grant_ids(&record).contains(&service_accounts),
            "{model} grants the service accounts"
        );
    }
    let staff = world.fake.model("staff").unwrap();
    assert!(!grant_ids(&staff).contains(&service_accounts));
}

#[tokio::test]
async fn the_accounts_of_programs_the_file_no_longer_lists_are_removed() {
    let world = World::new().await;
    world.fake.add_user("webchat", "webchat@service.local");
    world.fake.add_user("phone", "phone@service.local");
    world.fake.add_user("Ana Ruiz", "ana@example.test");
    world.fake.add_user("service.local fan", "fan@example.test");

    let report = world.run().await;

    assert!(report.failures.is_empty(), "{:?}", report.failures);
    let mut emails: Vec<_> = world
        .fake
        .users()
        .iter()
        .map(|user| user["email"].as_str().unwrap().to_owned())
        .collect();
    emails.sort();
    assert_eq!(
        emails,
        ["ana@example.test", "fan@example.test", "hub@service.local"]
    );
}

#[tokio::test]
async fn every_agent_model_calls_its_tools_natively_and_reads_files_with_grep() {
    let world = World::new().await;

    world.run().await;

    for model in ["guest", "phone", "staff"] {
        let record = world.fake.model(model).unwrap();
        assert_eq!(record["params"]["function_calling"], "native", "{model}");
        assert_eq!(
            record["meta"]["capabilities"],
            json!({"file_context": false, "citations": false, "file_upload": true}),
            "{model}"
        );
    }
}

#[tokio::test]
async fn the_open_webui_defaults_are_set_and_the_rest_of_each_setting_stays() {
    let world = World::new().await;
    let recorded = |name: &str, changes: Value| {
        let path = format!("{}/tests/fixtures/{name}.json", env!("CARGO_MANIFEST_DIR"));
        let mut object: Value =
            serde_json::from_str(&std::fs::read_to_string(path).unwrap()).unwrap();
        for (key, value) in changes.as_object().unwrap() {
            object[key] = value.clone();
        }
        object
    };

    let report = world.run().await;

    assert!(report.failures.is_empty(), "{:?}", report.failures);
    assert_eq!(
        world.fake.admin_config(),
        recorded(
            "admin_config",
            json!({"ENABLE_MEMORY_SYSTEM_CONTEXT": false})
        )
    );
    // The embedding engine and model, and the document reader, are the company's own.
    assert_eq!(
        world.fake.retrieval_config(),
        recorded(
            "retrieval_config",
            json!({
                "TEXT_SPLITTER": "token", "CHUNK_SIZE": 2000, "CHUNK_OVERLAP": 200, "TOP_K": 15,
                "BYPASS_EMBEDDING_AND_RETRIEVAL": true,
            })
        )
    );
    assert_eq!(
        world.fake.chats_config(),
        recorded("chats_config", json!({"ENABLE_CONTEXT_COMPACTION": true}))
    );
    assert_eq!(
        world.fake.tasks_config(),
        recorded(
            "tasks_config",
            json!({
                "ENABLE_AUTOCOMPLETE_GENERATION": false,
                "ENABLE_TAGS_GENERATION": false,
                "ENABLE_RETRIEVAL_QUERY_GENERATION": false,
                "ENABLE_FOLLOW_UP_GENERATION": false,
            })
        )
    );
}

#[tokio::test]
async fn a_setting_changed_by_hand_is_set_back_on_the_next_run() {
    let world = World::new().await;
    world.run().await;
    world
        .fake
        .set_retrieval_field("BYPASS_EMBEDDING_AND_RETRIEVAL", json!(false));
    world.fake.set_retrieval_field("TOP_K", json!(3));

    world.run().await;

    let retrieval = world.fake.retrieval_config();
    assert_eq!(retrieval["BYPASS_EMBEDDING_AND_RETRIEVAL"], true);
    assert_eq!(retrieval["TOP_K"], 15);
}

#[tokio::test]
async fn the_task_model_is_set_when_agents_yaml_names_one_and_left_alone_when_it_does_not() {
    let named = World::with_agents(&format!("task_model: small-model\n{}", support::AGENTS)).await;
    let unnamed = World::new().await;

    named.run().await;
    unnamed.run().await;

    let tasks = named.fake.tasks_config();
    assert_eq!(tasks["TASK_MODEL"], "small-model");
    assert_eq!(tasks["TASK_MODEL_EXTERNAL"], "small-model");
    assert_eq!(unnamed.fake.tasks_config()["TASK_MODEL_EXTERNAL"], "");
}

#[tokio::test]
async fn an_agent_can_set_the_chat_length_at_which_open_webui_summarizes() {
    let agents = support::AGENTS.replace(
        "    name: Staff\n",
        "    name: Staff\n    compact_token_threshold: 60000\n",
    );
    let world = World::with_agents(&agents).await;

    world.run().await;

    assert_eq!(
        world.fake.model("staff").unwrap()["params"]["compact_token_threshold"],
        60000
    );
}

// An admin agent on a stronger model and a phone agent on low effort, as a company migrating from
// an older setup needs.
fn agents_with_own_base_model_and_effort() -> String {
    support::AGENTS
        .replace(
            "    name: Staff\n",
            "    name: Staff\n    base_model: gpt-6-sol\n    effort: high\n",
        )
        .replace("    name: Phone\n", "    name: Phone\n    effort: low\n")
}

// A world whose models are on the recorded connections: number 0 (gpt-6-luna, gpt-6-sol) and number 1.
async fn world_with_own_base_model_and_effort() -> World {
    let world = World::with_agents(&agents_with_own_base_model_and_effort()).await;
    world.fake.add_provider_model("gpt-6-sol", 0);
    world
}

fn params_of(world: &World, model: &str) -> Value {
    world.fake.model(model).unwrap()["params"].clone()
}

#[tokio::test]
async fn an_agent_is_built_on_its_own_base_model_and_the_others_on_the_files() {
    let world = world_with_own_base_model_and_effort().await;

    let report = world.run().await;

    assert!(report.failures.is_empty(), "{:?}", report.failures);
    assert_eq!(
        world.fake.model("staff").unwrap()["base_model_id"],
        "gpt-6-sol"
    );
    assert_eq!(
        world.fake.model("guest").unwrap()["base_model_id"],
        "gpt-6-luna"
    );
}

#[tokio::test]
async fn every_base_model_an_agent_uses_is_hidden_and_granted_to_every_group() {
    let world = world_with_own_base_model_and_effort().await;

    world.run().await;

    let mut every_group = names(&world.fake.groups(), "id");
    every_group.sort();
    for base in ["gpt-6-luna", "gpt-6-sol"] {
        let record = world.fake.model(base).unwrap();
        assert_eq!(record["meta"]["hidden"], true, "{base}");
        assert_eq!(grant_ids(&record), every_group, "{base}");
    }
}

// The recorded connections use the Responses API, which refuses `reasoning_effort`: OpenAI answers
// "In the Responses API, this parameter has moved to 'reasoning.effort'".
#[tokio::test]
async fn on_a_responses_connection_an_effort_is_sent_as_reasoning_effort_in_custom_params() {
    let world = world_with_own_base_model_and_effort().await;

    let report = world.run().await;

    assert!(report.failures.is_empty(), "{:?}", report.failures);
    assert_eq!(
        params_of(&world, "phone")["custom_params"],
        json!({"reasoning": {"effort": "low"}})
    );
    assert_eq!(
        params_of(&world, "staff")["custom_params"],
        json!({"reasoning": {"effort": "high"}})
    );
    for agent in ["phone", "staff", "guest"] {
        assert_eq!(
            params_of(&world, agent).get("reasoning_effort"),
            None,
            "{agent}"
        );
    }
    assert_eq!(params_of(&world, "guest").get("custom_params"), None);
}

#[tokio::test]
async fn on_a_chat_completions_connection_an_effort_stays_the_reasoning_effort_param() {
    let world = world_with_own_base_model_and_effort().await;
    world.fake.set_api_type(0, "chat_completions");

    let report = world.run().await;

    assert!(report.failures.is_empty(), "{:?}", report.failures);
    assert_eq!(params_of(&world, "phone")["reasoning_effort"], "low");
    assert_eq!(params_of(&world, "staff")["reasoning_effort"], "high");
    assert_eq!(params_of(&world, "phone").get("custom_params"), None);
}

#[tokio::test]
async fn each_agent_follows_the_connection_of_its_own_base_model() {
    let agents = support::AGENTS.replace(
        "    name: Phone\n",
        "    name: Phone\n    base_model: muse-spark-1.3-contributor\n    effort: low\n",
    );
    let world = World::with_agents(
        &agents.replace("    name: Staff\n", "    name: Staff\n    effort: high\n"),
    )
    .await;
    world.fake.set_api_type(0, "chat_completions");

    let report = world.run().await;

    assert!(report.failures.is_empty(), "{:?}", report.failures);
    assert_eq!(
        params_of(&world, "phone")["custom_params"],
        json!({"reasoning": {"effort": "low"}})
    );
    assert_eq!(params_of(&world, "staff")["reasoning_effort"], "high");
}

#[tokio::test]
async fn a_second_run_after_a_version_that_wrote_the_chat_form_to_a_responses_connection_fixes_it()
{
    let world = world_with_own_base_model_and_effort().await;
    world.run().await;
    world
        .fake
        .set_model_param("phone", "reasoning_effort", json!("low"));
    world.fake.remove_model_param("phone", "custom_params");

    let report = world.run().await;

    assert!(report.failures.is_empty(), "{:?}", report.failures);
    let phone = params_of(&world, "phone");
    assert_eq!(phone.get("reasoning_effort"), None);
    assert_eq!(
        phone["custom_params"],
        json!({"reasoning": {"effort": "low"}})
    );
}

#[tokio::test]
async fn an_effort_whose_base_model_is_not_listed_is_reported_and_left_as_it_is() {
    let agents = support::AGENTS.replace(
        "    name: Phone\n",
        "    name: Phone\n    base_model: not-listed\n    effort: low\n",
    );
    let world = World::with_agents(&agents).await;
    world.run().await;
    world
        .fake
        .set_model_param("phone", "reasoning_effort", json!("high"));

    let report = world.run().await;

    assert_eq!(report.failures.len(), 1, "{:?}", report.failures);
    assert!(
        report.failures[0].contains("not-listed"),
        "{:?}",
        report.failures
    );
    assert_eq!(params_of(&world, "phone")["reasoning_effort"], "high");
    assert!(world.fake.model("staff").is_some());
}

#[tokio::test]
async fn a_second_run_with_an_effort_and_its_own_base_model_changes_nothing() {
    let world = world_with_own_base_model_and_effort().await;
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
async fn taking_the_effort_out_of_the_file_removes_it_and_leaves_the_params_a_person_set() {
    let mut world = world_with_own_base_model_and_effort().await;
    world.run().await;
    world
        .fake
        .set_model_param("phone", "temperature", json!(0.2));

    world.reload_agents(support::AGENTS);
    let report = world.run().await;

    assert!(report.failures.is_empty(), "{:?}", report.failures);
    let phone = params_of(&world, "phone");
    assert_eq!(phone.get("reasoning_effort"), None);
    assert_eq!(phone.get("custom_params"), None);
    assert_eq!(phone["temperature"], 0.2);
    assert_eq!(phone["system"], "You are the phone agent.\n");
}

#[tokio::test]
async fn an_effort_a_person_set_by_hand_on_an_agent_without_one_is_taken_away() {
    let world = World::new().await;
    world.run().await;
    world
        .fake
        .set_model_param("guest", "reasoning_effort", json!("high"));

    world.run().await;

    assert_eq!(params_of(&world, "guest").get("reasoning_effort"), None);
}

async fn terminal_with_key() -> World {
    let mut world = World::with_agents(&support::agents_with_terminal()).await;
    world.set_terminal_key("terminal-key");
    world
}

#[tokio::test]
async fn the_admin_agents_terminal_is_a_connection_only_its_groups_may_use() {
    let world = terminal_with_key().await;

    let report = world.run().await;

    assert!(report.failures.is_empty(), "{:?}", report.failures);
    let terminals = world.fake.terminals();
    assert_eq!(terminals.len(), 1);
    let terminal = &terminals[0];
    assert_eq!(terminal["id"], "hub-terminal");
    assert_eq!(terminal["url"], "http://open-terminal:8000");
    assert_eq!(terminal["key"], "terminal-key");
    assert_eq!(terminal["auth_type"], "bearer");
    assert_eq!(terminal["enabled"], true);
    // Open WebUI v0.13.0 (has_connection_access) reads `config.access_grants`.
    let grants = terminal["config"]["access_grants"].as_array().unwrap();
    assert_eq!(
        grants,
        &[json!({
            "principal_type": "group", "principal_id": id_of(&world, "AI-Admin"), "permission": "read"
        })]
    );
}

#[tokio::test]
async fn only_the_agent_that_has_the_terminal_opens_it() {
    let world = terminal_with_key().await;

    world.run().await;

    assert_eq!(
        world.fake.model("admin").unwrap()["meta"]["terminalId"],
        "hub-terminal"
    );
    for other in ["guest", "phone", "staff"] {
        assert_eq!(
            world.fake.model(other).unwrap()["meta"].get("terminalId"),
            None,
            "{other}"
        );
    }
}

#[tokio::test]
async fn a_second_run_with_a_terminal_changes_nothing() {
    let world = terminal_with_key().await;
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
async fn no_agent_with_a_terminal_means_no_connection_and_no_write_to_the_terminal_settings() {
    let mut world = World::new().await;
    world.set_terminal_key("terminal-key");

    let report = world.run().await;

    assert!(report.failures.is_empty(), "{:?}", report.failures);
    assert!(world.fake.terminals().is_empty());
    assert!(
        !world
            .requests()
            .await
            .iter()
            .any(|(method, path)| method == "POST" && path.ends_with("/configs/terminal_servers"))
    );
}

#[tokio::test]
async fn taking_the_terminal_out_of_agents_yaml_removes_the_connection_and_the_agents_terminal() {
    let mut world = terminal_with_key().await;
    world.run().await;

    world.reload_agents(&support::agents_with_terminal().replace("    terminal: true\n", ""));
    let report = world.run().await;

    assert!(report.failures.is_empty(), "{:?}", report.failures);
    assert!(world.fake.terminals().is_empty());
    assert_eq!(
        world.fake.model("admin").unwrap()["meta"].get("terminalId"),
        None
    );
}

#[tokio::test]
async fn a_terminal_the_company_added_by_hand_is_kept() {
    let mut world = terminal_with_key().await;
    world.fake.add_terminal(json!({
        "id": "company-terminal", "name": "Company", "url": "http://elsewhere:8000",
        "key": "theirs", "config": {"access_grants": []}
    }));

    world.run().await;
    let ids = |world: &World| names(&world.fake.terminals(), "id");
    assert_eq!(ids(&world), ["company-terminal", "hub-terminal"]);

    world.reload_agents(&support::agents_with_terminal().replace("    terminal: true\n", ""));
    world.run().await;
    assert_eq!(ids(&world), ["company-terminal"]);
}

#[tokio::test]
async fn an_agent_with_a_terminal_and_no_key_is_reported_and_keeps_the_terminal_it_has() {
    let world = World::with_agents(&support::agents_with_terminal()).await;

    let report = world.run().await;

    assert_eq!(report.failures.len(), 1, "{:?}", report.failures);
    assert!(
        report.failures[0].contains("OPENWEBUI_TERMINAL_API_KEY"),
        "{:?}",
        report.failures
    );
    assert!(world.fake.terminals().is_empty());
    // The agent is still made: the key can come later.
    assert!(world.fake.model("admin").is_some());
}

#[tokio::test]
async fn the_connection_keeps_what_open_webui_added_and_the_key_is_updated() {
    let mut world = terminal_with_key().await;
    world.run().await;
    let mut saved = world.fake.terminals();
    saved[0]["config"]["chat_uploads"] = json!("filesystem");
    saved[0]["forward_cookies"] = json!(true);
    world.fake.replace_terminals(saved);

    world.set_terminal_key("new-key");
    world.run().await;

    let terminal = &world.fake.terminals()[0];
    assert_eq!(terminal["key"], "new-key");
    assert_eq!(terminal["config"]["chat_uploads"], "filesystem");
    assert_eq!(terminal["forward_cookies"], true);
}

// The phone agent with two fallback models, which setup copies the agent for.
fn agents_with_phone_fallbacks(list: &str) -> String {
    support::AGENTS.replace(
        "    name: Phone\n",
        &format!("    name: Phone\n    effort: low\n    fallback_models: {list}\n"),
    )
}

const MUSE_COPY: &str = "phone-fallback-muse-spark-1.3-contributor";
const SOL_COPY: &str = "phone-fallback-gpt-6-sol";

async fn world_with_phone_fallbacks(list: &str) -> World {
    let world = World::with_agents(&agents_with_phone_fallbacks(list)).await;
    world.fake.add_provider_model("gpt-6-sol", 0);
    world
}

#[tokio::test]
async fn each_fallback_model_gets_a_hidden_copy_of_the_agent_on_that_model() {
    let world = world_with_phone_fallbacks("[muse-spark-1.3-contributor, gpt-6-sol]").await;

    let report = world.run().await;

    assert!(report.failures.is_empty(), "{:?}", report.failures);
    let phone = world.fake.model("phone").unwrap();
    for (copy, base) in [
        (MUSE_COPY, "muse-spark-1.3-contributor"),
        (SOL_COPY, "gpt-6-sol"),
    ] {
        let record = world.fake.model(copy).unwrap();
        assert_eq!(record["base_model_id"], base, "{copy}");
        assert_eq!(record["meta"]["hidden"], true, "{copy}");
        assert_eq!(
            record["params"]["system"], phone["params"]["system"],
            "{copy}"
        );
        assert_eq!(
            record["meta"]["toolIds"], phone["meta"]["toolIds"],
            "{copy}"
        );
        assert_eq!(grant_ids(&record), grant_ids(&phone), "{copy}");
    }
    assert_eq!(
        world.fake.model(SOL_COPY).unwrap()["name"],
        "Phone (fallback gpt-6-sol)"
    );
    assert_eq!(phone["base_model_id"], "gpt-6-luna");
    assert_eq!(phone["meta"]["hidden"], false);
}

#[tokio::test]
async fn a_copy_writes_the_effort_in_the_form_of_its_own_models_connection() {
    let world = world_with_phone_fallbacks("[muse-spark-1.3-contributor, gpt-6-sol]").await;

    world.run().await;

    assert_eq!(
        params_of(&world, MUSE_COPY)["custom_params"],
        json!({"reasoning": {"effort": "low"}})
    );
}

#[tokio::test]
async fn every_fallback_model_is_hidden_and_granted_to_every_group() {
    let world = world_with_phone_fallbacks("[muse-spark-1.3-contributor, gpt-6-sol]").await;

    world.run().await;

    let mut every_group = names(&world.fake.groups(), "id");
    every_group.sort();
    for base in ["muse-spark-1.3-contributor", "gpt-6-sol"] {
        let record = world.fake.model(base).unwrap();
        assert_eq!(record["meta"]["hidden"], true, "{base}");
        assert_eq!(grant_ids(&record), every_group, "{base}");
    }
}

#[tokio::test]
async fn a_model_taken_out_of_the_list_loses_its_copy_and_the_other_stays() {
    let mut world = world_with_phone_fallbacks("[muse-spark-1.3-contributor, gpt-6-sol]").await;
    world.run().await;
    world.reload_agents(&agents_with_phone_fallbacks("[muse-spark-1.3-contributor]"));

    let report = world.run().await;

    assert!(report.failures.is_empty(), "{:?}", report.failures);
    assert!(world.fake.model(MUSE_COPY).is_some());
    assert!(world.fake.model(SOL_COPY).is_none());
}

#[tokio::test]
async fn a_second_run_with_fallback_models_changes_nothing() {
    let world = world_with_phone_fallbacks("[muse-spark-1.3-contributor, gpt-6-sol]").await;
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
