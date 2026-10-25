use super::*;

// The shape of the experiment's agents.yaml, with the schema's names.
const FILE: &str = "
base_model: gpt-6-luna
servers:
  dab:
    url: https://dab.example.test/mcp
    headers: { CF-Access-Client-Id: CF_ACCESS_CLIENT_ID }
  kb:
    url: http://kb:8791/mcp
service_accounts: [glue, sideband]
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
    assert_eq!(file.service_accounts, ["glue", "sideband"]);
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
