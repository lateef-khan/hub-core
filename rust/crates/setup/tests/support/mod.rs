#![allow(dead_code, unused_imports)] // each test file uses part of this
//! Setup wired to an Open WebUI that a fake plays, with an `agents.yaml` and Python files on disk.

mod fake_open_webui;

use secrecy::SecretString;
use std::collections::BTreeMap;
use std::fs;
use std::path::Path;

use open_webui::OpenWebUiClient;
use serde_json::Value;
use setup::agents_file::AgentsFile;
use setup::apply::{Apply, Report};
use setup::python_files::PythonFiles;
use setup::skill_files::SkillFiles;
use setup::terminal::Terminal;
use wiremock::matchers::any;
use wiremock::{Mock, MockServer};

pub use fake_open_webui::FakeOpenWebUi;

/// Three agents with their tool lists, plus the admin agent.
pub const AGENTS: &str = "
base_model: gpt-6-luna
servers:
  dab:
    url: https://dab.example.test/mcp
    headers: { CF-Access-Client-Id: CF_ACCESS_CLIENT_ID, CF-Access-Client-SecretString: CF_ACCESS_CLIENT_SECRET }
  kb:
    url: http://kb:8791/mcp
service_accounts: [hub]
agents:
  guest:
    model: guest
    name: Guest
    prompt: prompts/guest.md
    groups: [AI-Guest, Service accounts]
    tools:
      dab: [find_model, search_parts, check_unit, my_unit]
      kb: [search]
    python_tools: [chatwoot_handoff]
  phone:
    model: phone
    name: Phone
    prompt: prompts/phone.md
    groups: [AI-Guest, Service accounts]
    tools:
      dab: [find_model, search_parts, check_unit, my_unit]
      kb: [search]
    python_tools: [phone_call]
  staff:
    model: staff
    name: Staff
    prompt: prompts/staff.md
    groups: [AI-Staff, AI-Admin]
    tools:
      dab: [find_model, search_parts, check_unit, dealer_prices, get_unit, find_units, get_service_history_by_sn, get_work_orders, get_invoice_full]
      kb: [search]
";

pub struct World {
    pub server: MockServer,
    pub fake: FakeOpenWebUi,
    client: OpenWebUiClient,
    file: AgentsFile,
    python: PythonFiles,
    skills: SkillFiles,
    secrets: BTreeMap<String, SecretString>,
    logo: Option<setup::logo::Logo>,
    terminal: Option<Terminal>,
    _dir: tempfile::TempDir,
}

impl World {
    pub async fn new() -> Self {
        Self::with_agents(AGENTS).await
    }

    /// Like `new`, with this `agents.yaml` (the same three agents, prompts and tools).
    pub async fn with_agents(agents: &str) -> Self {
        let dir = tempfile::tempdir().unwrap();
        let root = dir.path();
        write(&root.join("agents.yaml"), agents);
        for agent in ["guest", "phone", "staff", "admin"] {
            write(
                &root.join(format!("prompts/{agent}.md")),
                &format!("You are the {agent} agent.\n"),
            );
        }
        write(
            &root.join("hub/tools/phone_call.py"),
            "\"\"\"\ntitle: Phone call\n\"\"\"\nclass Tools: pass\n",
        );
        write(
            &root.join("hub/tools/chatwoot_handoff.py"),
            "\"\"\"\ntitle: Chatwoot handoff\n\"\"\"\nclass Tools: pass\n",
        );
        write(
            &root.join("hub/filters/model_tools.py"),
            "\"\"\"\ntitle: Model tools on API calls\n\"\"\"\nclass Filter: pass\n",
        );

        let server = MockServer::start().await;
        let fake = FakeOpenWebUi::new();
        Mock::given(any())
            .respond_with(fake.clone())
            .mount(&server)
            .await;

        let file = AgentsFile::load(&root.join("agents.yaml")).unwrap();
        let python = PythonFiles::load(&root.join("hub"), None, None).unwrap();
        let skills = SkillFiles::load(&root.join("hub"), &root.join("skills")).unwrap();
        let secrets = BTreeMap::from([
            (
                "CF_ACCESS_CLIENT_ID".to_owned(),
                SecretString::from("id-value"),
            ),
            (
                "CF_ACCESS_CLIENT_SECRET".to_owned(),
                SecretString::from("secret-value"),
            ),
        ]);
        let client = OpenWebUiClient::new(
            server.uri().parse().unwrap(),
            SecretString::from("admin-key"),
        );
        Self {
            server,
            fake,
            client,
            file,
            python,
            skills,
            secrets,
            logo: None,
            terminal: None,
            _dir: dir,
        }
    }

    pub async fn run(&self) -> Report {
        Apply::new(
            &self.client,
            &self.file,
            &self.python,
            &self.skills,
            self.logo.as_ref(),
            self.terminal.as_ref(),
            &self.secrets,
        )
        .run()
        .await
    }

    /// Puts `skills/<id>/SKILL.md` beside `agents.yaml`, as a company keeps its skills, and reads
    /// the skills again.
    pub fn write_company_skill(&mut self, id: &str, text: &str) {
        let root = self._dir.path();
        write(&root.join(format!("skills/{id}/SKILL.md")), text);
        self.skills = SkillFiles::load(&root.join("hub"), &root.join("skills")).unwrap();
    }

    /// Puts a Markdown doc at `path` in the company's skills folder (`company/hours.md`), and
    /// reads the skill files again.
    pub fn write_company_doc(&mut self, path: &str, text: &str) {
        let root = self._dir.path();
        write(&root.join("skills").join(path), text);
        self.skills = SkillFiles::load(&root.join("hub"), &root.join("skills")).unwrap();
    }

    /// Puts a Python filter in the company's filters folder, and reads the Python files again.
    pub fn write_company_filter(&mut self, id: &str, code: &str) {
        let root = self._dir.path();
        write(&root.join(format!("company_filters/{id}.py")), code);
        self.python =
            PythonFiles::load(&root.join("hub"), None, Some(&root.join("company_filters")))
                .unwrap();
    }

    /// Puts `skills/<id>/SKILL.md` in Hub Core's folder, and reads the skills again.
    pub fn write_hub_skill(&mut self, id: &str, text: &str) {
        let root = self._dir.path();
        write(&root.join(format!("hub/skills/{id}/SKILL.md")), text);
        self.skills = SkillFiles::load(&root.join("hub"), &root.join("skills")).unwrap();
    }

    /// The environment holds this password for `name` from now on, as after a run wrote it into
    /// the secrets file.
    pub fn store_password(&mut self, name: &str, password: &str) {
        self.secrets
            .insert(name.to_owned(), SecretString::from(password));
    }

    /// The environment holds `value` for `name` from now on, as when the secrets file has it.
    pub fn set_secret(&mut self, name: &str, value: &str) {
        self.secrets
            .insert(name.to_owned(), SecretString::from(value));
    }

    /// The environment no longer holds `name`, as when the company forgets to set it.
    pub fn forget_secret(&mut self, name: &str) {
        self.secrets.remove(name);
    }

    /// Makes the Hub terminal reachable at the compose service's address with this key.
    pub fn set_terminal_key(&mut self, key: &str) {
        self.terminal = Some(Terminal {
            url: Terminal::DEFAULT_URL.to_owned(),
            key: SecretString::from(key),
        });
    }

    /// Reads this `agents.yaml` from now on, as after the company edits the file.
    pub fn reload_agents(&mut self, agents: &str) {
        let path = self._dir.path().join("agents.yaml");
        write(&path, agents);
        self.file = AgentsFile::load(&path).unwrap();
    }

    /// Makes `bytes` the brand logo from now on.
    pub fn set_logo(&mut self, bytes: &[u8]) {
        let path = self._dir.path().join("logo");
        fs::write(&path, bytes).unwrap();
        self.logo = Some(setup::logo::Logo::load(&path).unwrap());
    }

    /// `(method, path)` of every request so far.
    pub async fn requests(&self) -> Vec<(String, String)> {
        self.server
            .received_requests()
            .await
            .unwrap()
            .iter()
            .map(|request| (request.method.to_string(), request.url.path().to_owned()))
            .collect()
    }
}

/// The calls that change what Open WebUI holds, apart from the sign-in and the account calls that
/// give a service account its key (a key needs a new password every time).
pub fn writes(requests: &[(String, String)]) -> Vec<&(String, String)> {
    const KEY_CALLS: [&str; 3] = [
        "/api/v1/auths/signin",
        "/api/v1/auths/api_key",
        "/api/v1/auths/add",
    ];
    requests
        .iter()
        .filter(|(method, path)| match method.as_str() {
            "DELETE" => true,
            "POST" => {
                !KEY_CALLS.iter().any(|call| path.starts_with(call))
                    && !path.starts_with("/api/v1/users")
            }
            _ => false,
        })
        .collect()
}

fn write(path: &Path, text: &str) {
    fs::create_dir_all(path.parent().unwrap()).unwrap();
    fs::write(path, text).unwrap();
}

pub fn names(values: &[Value], key: &str) -> Vec<String> {
    values
        .iter()
        .map(|value| value[key].as_str().unwrap().to_owned())
        .collect()
}

/// `AGENTS` with an admin agent that has the Hub terminal. Only AI-Admin may use that agent.
pub fn agents_with_terminal() -> String {
    format!(
        "{AGENTS}  admin:
    model: admin
    name: Admin
    prompt: prompts/admin.md
    groups: [AI-Admin]
    terminal: true
"
    )
}
