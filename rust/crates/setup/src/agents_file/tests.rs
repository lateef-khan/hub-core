use super::*;

// The shape of agents.yaml, with the schema's names.
const FILE: &str = "
base_model: gpt-6-luna
servers:
  dab:
    url: https://dab.example.test/mcp
    headers: { CF-Access-Client-Id: CF_ACCESS_CLIENT_ID }
  kb:
    url: http://kb:8791/mcp
service_accounts: [webchat, phone]
agents:
  guest:
    model: guest
    name: Guest
    prompt: prompts/guest.md
    groups: [AI-Guest]
    tools:
      dab: [find_model, search_parts]
      kb: [search]
  staff:
    model: staff
    name: Staff
    prompt: prompts/staff.md
    groups: [AI-Staff, AI-Admin]
    python_tools: [phone_call]
";

#[test]
fn a_file_in_the_plans_shape_is_read() {
    let file = AgentsFile::parse(FILE).unwrap();

    assert_eq!(file.base_model, "gpt-6-luna");
    assert_eq!(file.service_accounts, ["webchat", "phone"]);
    assert_eq!(
        file.agents["guest"].tools["dab"],
        ["find_model", "search_parts"]
    );
    assert_eq!(
        file.servers["dab"].headers["CF-Access-Client-Id"],
        "CF_ACCESS_CLIENT_ID"
    );
}

#[test]
fn roles_and_secret_names_are_collected_from_every_agent_and_server() {
    let file = AgentsFile::parse(FILE).unwrap();

    assert_eq!(
        file.roles().into_iter().collect::<Vec<_>>(),
        ["AI-Admin", "AI-Guest", "AI-Staff"]
    );
    assert_eq!(
        file.secret_names().into_iter().collect::<Vec<_>>(),
        ["CF_ACCESS_CLIENT_ID"]
    );
    assert_eq!(
        file.python_tool_ids().into_iter().collect::<Vec<_>>(),
        ["phone_call"]
    );
}

#[test]
fn a_misspelled_key_is_refused() {
    let text = FILE.replace("service_accounts", "service_acounts");

    let error = AgentsFile::parse(&text).unwrap_err();

    assert!(error.to_string().contains("service_acounts"), "{error}");
}

#[test]
fn an_agent_that_uses_an_undefined_server_is_refused() {
    let mut file = AgentsFile::parse(FILE).unwrap();
    file.servers.remove("kb");

    let error = file.check().unwrap_err();

    assert_eq!(
        error.to_string(),
        "the agent guest uses the server kb, which the file does not define"
    );
}

#[test]
fn an_agent_with_no_group_is_refused() {
    let mut file = AgentsFile::parse(FILE).unwrap();
    file.agents.get_mut("staff").unwrap().groups.clear();

    let error = file.check().unwrap_err();

    assert!(matches!(error, AgentsFileError::NoGroups { agent } if agent == "staff"));
}

#[test]
fn an_agent_has_no_terminal_unless_the_file_says_so() {
    let file = AgentsFile::parse(&format!(
        "{FILE}  admin:
    model: admin
    name: Admin
    prompt: prompts/admin.md
    groups: [AI-Admin]
    terminal: true
"
    ))
    .unwrap();

    assert!(file.agents["admin"].terminal);
    assert!(!file.agents["guest"].terminal);
}

const WITH_SKILLS: &str = "
base_model: gpt-6-luna
agents:
  guest:
    model: guest
    name: Guest
    prompt: prompts/guest.md
    groups: [AI-Guest]
    skills: [vat-rules, returns]
    pinned: [tone]
  staff:
    model: staff
    name: Staff
    prompt: prompts/staff.md
    groups: [AI-Staff]
    skills: [vat-rules]
";

#[test]
fn the_skills_and_pinned_parts_of_an_agent_are_read_and_default_to_none() {
    let file = AgentsFile::parse(WITH_SKILLS).unwrap();

    assert_eq!(file.agents["guest"].skills, ["vat-rules", "returns"]);
    assert_eq!(file.agents["guest"].pinned, ["tone"]);
    assert!(file.agents["staff"].pinned.is_empty());
    assert!(
        AgentsFile::parse(FILE).unwrap().agents["guest"]
            .skills
            .is_empty()
    );
}

#[test]
fn a_skill_is_readable_by_the_roles_of_every_agent_that_lists_it() {
    let file = AgentsFile::parse(WITH_SKILLS).unwrap();

    let roles = file.skill_roles();

    assert_eq!(
        roles["vat-rules"].iter().copied().collect::<Vec<_>>(),
        ["AI-Guest", "AI-Staff"]
    );
    assert_eq!(
        roles["returns"].iter().copied().collect::<Vec<_>>(),
        ["AI-Guest"]
    );
    assert!(!roles.contains_key("tone"));
}

#[test]
fn a_part_that_is_pinned_and_a_skill_of_the_same_agent_is_refused() {
    let file = AgentsFile::parse(&WITH_SKILLS.replace("pinned: [tone]", "pinned: [tone, returns]"))
        .unwrap();

    let error = file.check().unwrap_err();

    assert_eq!(
        error.to_string(),
        "the agent guest lists returns as a skill and as a pinned part; it can be only one"
    );
}

#[test]
fn a_part_pinned_by_one_agent_may_be_a_skill_of_another() {
    let file = AgentsFile::parse(&WITH_SKILLS.replace("skills: [vat-rules]\n", "skills: [tone]\n"))
        .unwrap();

    file.check().unwrap();
}

#[test]
fn a_skill_name_open_webui_would_refuse_as_an_id_is_refused() {
    let file =
        AgentsFile::parse(&WITH_SKILLS.replace("[vat-rules, returns]", "[VAT Rules]")).unwrap();

    let error = file.check().unwrap_err();

    assert!(matches!(
        error,
        AgentsFileError::BadSkillName { agent, name } if agent == "guest" && name == "VAT Rules"
    ));
}

const WITH_EFFORT: &str = "
base_model: gpt-6-luna
agents:
  phone:
    model: phone
    name: Phone
    prompt: prompts/phone.md
    groups: [AI-Guest]
    effort: low
  admin:
    model: admin
    name: Admin
    prompt: prompts/admin.md
    groups: [AI-Admin]
    base_model: gpt-6-sol
    effort: high
  guest:
    model: guest
    name: Guest
    prompt: prompts/guest.md
    groups: [AI-Guest]
";

#[test]
fn an_agent_may_name_its_own_base_model_and_an_effort_and_has_neither_by_default() {
    let file = AgentsFile::parse(WITH_EFFORT).unwrap();

    assert_eq!(file.base_model_of(&file.agents["admin"]), "gpt-6-sol");
    assert_eq!(file.base_model_of(&file.agents["phone"]), "gpt-6-luna");
    assert_eq!(file.agents["admin"].effort, Some(Effort::High));
    assert_eq!(file.agents["phone"].effort, Some(Effort::Low));
    assert_eq!(file.agents["guest"].effort, None);
    assert_eq!(file.agents["guest"].base_model, None);
    file.check().unwrap();
}

#[test]
fn the_base_models_are_the_files_and_every_one_an_agent_names() {
    let file = AgentsFile::parse(WITH_EFFORT).unwrap();

    assert_eq!(
        file.base_models().into_iter().collect::<Vec<_>>(),
        ["gpt-6-luna", "gpt-6-sol"]
    );
}

#[test]
fn an_effort_is_low_medium_or_high_and_any_other_word_is_refused_with_the_choices() {
    let text = WITH_EFFORT.replace("effort: high", "effort: extreme");

    let error = AgentsFile::parse(&text).unwrap_err();

    let message = error.to_string();
    assert!(message.contains("extreme"), "{message}");
    assert!(message.contains("`low`, `medium`, `high`"), "{message}");
    assert_eq!(
        AgentsFile::parse(&WITH_EFFORT.replace("effort: high", "effort: medium"))
            .unwrap()
            .agents["admin"]
            .effort,
        Some(Effort::Medium)
    );
}

#[test]
fn an_agent_with_a_blank_base_model_is_refused() {
    let file = AgentsFile::parse(&WITH_EFFORT.replace("base_model: gpt-6-sol", "base_model: \"\""))
        .unwrap();

    let error = file.check().unwrap_err();

    assert_eq!(
        error.to_string(),
        "the agent admin has a blank base_model: name a model or leave the key out"
    );
}

const WITH_FALLBACKS: &str = "
base_model: gpt-6-luna
agents:
  phone:
    model: phone
    name: Phone
    prompt: prompts/phone.md
    groups: [AI-Guest]
    fallback_models: [muse-spark-1.3-contributor, gpt-6-sol]
  guest:
    model: guest
    name: Guest
    prompt: prompts/guest.md
    groups: [AI-Guest]
";

fn with_fallbacks(list: &str) -> AgentsFile {
    AgentsFile::parse(&WITH_FALLBACKS.replace("[muse-spark-1.3-contributor, gpt-6-sol]", list))
        .unwrap()
}

#[test]
fn the_fallback_models_of_an_agent_are_read_in_order_and_default_to_none() {
    let file = AgentsFile::parse(WITH_FALLBACKS).unwrap();

    assert_eq!(
        file.agents["phone"].fallback_models,
        ["muse-spark-1.3-contributor", "gpt-6-sol"]
    );
    assert!(file.agents["guest"].fallback_models.is_empty());
}

#[test]
fn every_fallback_model_is_a_base_model_to_hide_and_grant() {
    let file = AgentsFile::parse(WITH_FALLBACKS).unwrap();

    assert_eq!(
        file.base_models().into_iter().collect::<Vec<_>>(),
        ["gpt-6-luna", "gpt-6-sol", "muse-spark-1.3-contributor"]
    );
}

#[test]
fn a_blank_duplicate_or_own_fallback_model_is_refused() {
    let blank = with_fallbacks("[gpt-6-sol, ' ']").check().unwrap_err();
    let twice = with_fallbacks("[gpt-6-sol, gpt-6-sol]")
        .check()
        .unwrap_err();
    let own = with_fallbacks("[gpt-6-luna]").check().unwrap_err();

    assert_eq!(
        blank.to_string(),
        "the agent phone has a blank fallback model: name a model or take it out of the list"
    );
    assert_eq!(
        twice.to_string(),
        "the agent phone lists the fallback model gpt-6-sol twice (names that differ only in case or punctuation are the same)"
    );
    assert_eq!(
        own.to_string(),
        "the agent phone lists gpt-6-luna as a fallback model, but it is already built on it"
    );
}

// Both give the copy id phone-fallback-openai-gpt-5, so one copy would overwrite the other.
#[test]
fn two_fallback_models_that_differ_only_in_case_or_punctuation_are_refused() {
    let error = with_fallbacks("[OpenAI/GPT-5, 'openai:gpt-5']")
        .check()
        .unwrap_err();

    assert_eq!(
        error.to_string(),
        "the agent phone lists the fallback model openai:gpt-5 twice (names that differ only in case or punctuation are the same)"
    );
}

// The ERP server sends each agent its own key; the docs server sends one shared key.
const WITH_AGENT_KEYS: &str = "
base_model: gpt-6-luna
servers:
  erp:
    url: http://erpnext:8080/api/v2/mcp
    agent_headers: { Authorization: ERPNEXT_AGENT_AUTH }
  docs:
    url: https://docs.example.test/mcp
    headers: { Authorization: DOCS_TOKEN }
agents:
  guest:
    model: guest
    name: Guest
    prompt: prompts/guest.md
    groups: [AI-Guest]
    tools:
      erp: [get_document]
  mail-drafter:
    model: mail-drafter
    name: Mail drafter
    prompt: prompts/mail-drafter.md
    groups: [AI-Staff]
    tools:
      erp: [list_documents, get_document]
      docs: [search]
  staff:
    model: staff
    name: Staff
    prompt: prompts/staff.md
    groups: [AI-Staff]
    tools:
      docs: [search]
";

#[test]
fn each_agent_that_uses_a_server_with_agent_headers_has_its_own_key_name() {
    let file = AgentsFile::parse(WITH_AGENT_KEYS).unwrap();

    assert_eq!(
        file.agent_keys(Some("ERPNEXT_AGENT_AUTH"))
            .into_iter()
            .collect::<Vec<_>>(),
        [
            ("guest", "ERPNEXT_AGENT_AUTH_GUEST".to_owned()),
            ("mail-drafter", "ERPNEXT_AGENT_AUTH_MAIL_DRAFTER".to_owned()),
        ]
    );
    assert_eq!(
        file.agent_secret_names().into_iter().collect::<Vec<_>>(),
        [
            "ERPNEXT_AGENT_AUTH_GUEST",
            "ERPNEXT_AGENT_AUTH_MAIL_DRAFTER"
        ]
    );
    assert_eq!(
        file.secret_names().into_iter().collect::<Vec<_>>(),
        ["DOCS_TOKEN"]
    );
    assert!(file.agent_keys(Some("DOCS_TOKEN")).is_empty());
    file.check().unwrap();
}

#[test]
fn two_agents_whose_ids_give_the_same_key_name_are_refused() {
    let text = WITH_AGENT_KEYS
        .replace("  staff:\n", "  mail_drafter:\n")
        .replace(
            "    tools:\n      docs: [search]\n",
            "    tools:\n      erp: [get_document]\n",
        );
    let file = AgentsFile::parse(&text).unwrap();

    let error = file.check().unwrap_err();

    assert_eq!(
        error.to_string(),
        "the agents mail-drafter and mail_drafter both get the key ERPNEXT_AGENT_AUTH_MAIL_DRAFTER: rename one"
    );
}

#[test]
fn an_agent_with_its_own_key_needs_an_id_of_lower_case_letters_digits_dash_and_underscore() {
    let text = WITH_AGENT_KEYS.replace("  guest:\n", "  Guest Desk:\n");
    let file = AgentsFile::parse(&text).unwrap();

    let error = file.check().unwrap_err();

    assert_eq!(
        error.to_string(),
        "the agent Guest Desk gets its own key from a server's agent_headers, so its id may hold only lower-case letters, digits, - and _"
    );
}
