use std::collections::BTreeMap;
use std::sync::{Arc, Mutex};

use serde_json::{Value, json};
use wiremock::{Request, Respond, ResponseTemplate};

/// The parts of Open WebUI that setup talks to. It keeps what it is given, so a second run sees
/// what the first one made. Answer shapes follow Open WebUI v0.12.3.
#[derive(Clone, Default)]
pub struct FakeOpenWebUi {
    state: Arc<Mutex<State>>,
}

#[derive(Default)]
struct State {
    users: Vec<Value>,
    groups: Vec<Value>,
    /// `(group id, user id)` of each member.
    members: Vec<(String, String)>,
    models: BTreeMap<String, Value>,
    /// The AI connections, as `GET /openai/config` answers them.
    openai_config: Option<Value>,
    /// The provider's own models, which `GET /api/models` lists with the connection each is from.
    provider_models: Vec<Value>,
    connections: Vec<Value>,
    /// `None` until a connection is saved, as Open WebUI v0.12.3 answers null before that.
    terminals: Option<Vec<Value>>,
    tools: BTreeMap<String, Value>,
    /// Skills by id, as Open WebUI v0.12.3 keeps them: the files, the labels, the readers and a
    /// version that changes with every write.
    skills: BTreeMap<String, Value>,
    functions: BTreeMap<String, Value>,
    /// A POST to a path that starts with this answers 500.
    refuse: Option<String>,
    /// A group by this name is not listed, and making it answers 500.
    refused_group: Option<String>,
    /// The admin settings setup reads and writes, as Open WebUI v0.12.3 answered them.
    admin_config: Option<Value>,
    retrieval: Option<Value>,
    chats_config: Option<Value>,
    tasks_config: Option<Value>,
}

impl FakeOpenWebUi {
    /// An Open WebUI on its first start: the admin settings are the ones the recorded answers show.
    pub fn new() -> Self {
        let fake = Self::default();
        {
            let mut state = fake.state.lock().unwrap();
            state.admin_config = Some(recorded("admin_config"));
            state.openai_config = Some(recorded("openai_config"));
            state.provider_models = recorded("provider_models")["data"]
                .as_array()
                .cloned()
                .unwrap();
            state.retrieval = Some(recorded("retrieval_config"));
            state.chats_config = Some(recorded("chats_config"));
            state.tasks_config = Some(recorded("tasks_config"));
        }
        fake
    }

    pub fn admin_config(&self) -> Value {
        self.state.lock().unwrap().admin_config.clone().unwrap()
    }

    pub fn retrieval_config(&self) -> Value {
        self.state.lock().unwrap().retrieval.clone().unwrap()
    }

    pub fn chats_config(&self) -> Value {
        self.state.lock().unwrap().chats_config.clone().unwrap()
    }

    pub fn tasks_config(&self) -> Value {
        self.state.lock().unwrap().tasks_config.clone().unwrap()
    }

    /// Changes one field of the retrieval settings, as a person does in the admin panel.
    pub fn set_retrieval_field(&self, field: &str, value: Value) {
        self.state.lock().unwrap().retrieval.as_mut().unwrap()[field] = value;
    }

    /// An account that was there before this run, with this address.
    pub fn add_user(&self, name: &str, email: &str) {
        let mut state = self.state.lock().unwrap();
        let id = format!("old-{}", state.users.len() + 1);
        state.users.push(json!({
            "id": id, "name": name, "email": email, "role": "user",
            "profile_image_url": "/user.png",
        }));
        drop(state);
    }

    pub fn users(&self) -> Vec<Value> {
        self.state.lock().unwrap().users.clone()
    }

    /// The ids of the users in the group.
    pub fn members_of(&self, group_id: &str) -> Vec<String> {
        self.state
            .lock()
            .unwrap()
            .members
            .iter()
            .filter(|(group, _)| group == group_id)
            .map(|(_, user)| user.clone())
            .collect()
    }

    pub fn refuse_posts_to(&self, prefix: &str) {
        self.state.lock().unwrap().refuse = Some(prefix.to_owned());
    }

    pub fn refuse_group(&self, name: &str) {
        self.state.lock().unwrap().refused_group = Some(name.to_owned());
    }

    /// Saves a connection the way a person does in the admin settings.
    pub fn add_connection(&self, connection: Value) {
        self.state.lock().unwrap().connections.push(connection);
    }

    /// Replaces the saved connection that has the same id, the way Open WebUI keeps it.
    pub fn set_connection(&self, connection: Value) {
        let mut state = self.state.lock().unwrap();
        let saved = state
            .connections
            .iter_mut()
            .find(|c| c["info"]["id"] == connection["info"]["id"])
            .unwrap();
        *saved = connection;
        drop(state);
    }

    /// Sets the API type of the AI connection at `index`, as a person does in the admin settings.
    pub fn set_api_type(&self, index: usize, api_type: &str) {
        self.state.lock().unwrap().openai_config.as_mut().unwrap()["OPENAI_API_CONFIGS"]
            [index.to_string()]["api_type"] = json!(api_type);
    }

    /// Lists one more provider model, from the AI connection at `index`. It has the shape of the
    /// recorded rows.
    pub fn add_provider_model(&self, id: &str, index: usize) {
        let mut state = self.state.lock().unwrap();
        let mut row = state.provider_models[0].clone();
        row["id"] = json!(id);
        row["name"] = json!(id);
        row["urlIdx"] = json!(index);
        state.provider_models.push(row);
    }

    pub fn model(&self, id: &str) -> Option<Value> {
        self.state.lock().unwrap().models.get(id).cloned()
    }

    /// The ids of every saved model, in order.
    pub fn model_ids(&self) -> Vec<String> {
        self.state.lock().unwrap().models.keys().cloned().collect()
    }

    /// Sets a param of a saved model the way a person does in the model editor.
    pub fn set_model_param(&self, id: &str, key: &str, value: Value) {
        self.state.lock().unwrap().models.get_mut(id).unwrap()["params"][key] = value;
    }

    /// Sets a switch of a saved model's `meta.builtinTools` the way a person does in the model
    /// editor.
    pub fn set_builtin_tool(&self, id: &str, key: &str, value: Value) {
        self.state.lock().unwrap().models.get_mut(id).unwrap()["meta"]["builtinTools"][key] = value;
    }

    /// Removes a param of a saved model the way a person does in the model editor.
    pub fn remove_model_param(&self, id: &str, key: &str) {
        self.state.lock().unwrap().models.get_mut(id).unwrap()["params"]
            .as_object_mut()
            .unwrap()
            .remove(key);
    }

    pub fn connections(&self) -> Vec<Value> {
        self.state.lock().unwrap().connections.clone()
    }

    /// Saves a terminal connection the way a person does in the admin settings.
    pub fn add_terminal(&self, connection: Value) {
        self.state
            .lock()
            .unwrap()
            .terminals
            .get_or_insert_with(Vec::new)
            .push(connection);
    }

    /// Replaces the saved terminal connections, as a person editing them does.
    pub fn replace_terminals(&self, connections: Vec<Value>) {
        self.state.lock().unwrap().terminals = Some(connections);
    }

    pub fn terminals(&self) -> Vec<Value> {
        self.state
            .lock()
            .unwrap()
            .terminals
            .clone()
            .unwrap_or_default()
    }

    pub fn groups(&self) -> Vec<Value> {
        self.state.lock().unwrap().groups.clone()
    }

    pub fn tool(&self, id: &str) -> Option<Value> {
        self.state.lock().unwrap().tools.get(id).cloned()
    }

    pub fn skill(&self, id: &str) -> Option<Value> {
        self.state.lock().unwrap().skills.get(id).cloned()
    }

    pub fn skill_ids(&self) -> Vec<String> {
        self.state.lock().unwrap().skills.keys().cloned().collect()
    }

    /// A skill that a person made in the workspace, or that setup made earlier when `tags` holds
    /// its label. `SKILL.md` is the only file.
    pub fn add_skill(&self, id: &str, name: &str, tags: &[&str]) {
        let mut state = self.state.lock().unwrap();
        state.skills.insert(
            id.to_owned(),
            json!({
                "id": id, "name": name, "description": "made by hand",
                "files": [{"path": "SKILL.md", "content": "by hand"}],
                "meta": {"i18n": null, "tags": tags}, "is_active": true,
                "access_grants": [], "version_id": "v1",
            }),
        );
        drop(state);
    }

    pub fn function(&self, id: &str) -> Option<Value> {
        self.state.lock().unwrap().functions.get(id).cloned()
    }
}

fn recorded(name: &str) -> Value {
    let path = format!("{}/tests/fixtures/{name}.json", env!("CARGO_MANIFEST_DIR"));
    serde_json::from_str(&std::fs::read_to_string(path).unwrap()).unwrap()
}

fn reply(status: u16, body: &Value) -> ResponseTemplate {
    ResponseTemplate::new(status).set_body_raw(body.to_string(), "application/json")
}

fn not_found() -> ResponseTemplate {
    reply(
        404,
        &json!({"detail": "We could not find what you're looking for :/"}),
    )
}

/// What a create or an update leaves in Open WebUI: the grants get ids, `name` and the files are
/// the ones sent.
fn saved_skill(id: &str, body: &Value, version: &str) -> Value {
    let grants: Vec<Value> = body["access_grants"]
        .as_array()
        .cloned()
        .unwrap_or_default()
        .into_iter()
        .map(|grant| {
            json!({
                "id": format!("a-{id}-{}", grant["principal_id"].as_str().unwrap_or_default()),
                "resource_type": "skill", "resource_id": id,
                "principal_type": grant["principal_type"], "principal_id": grant["principal_id"],
                "permission": grant["permission"],
            })
        })
        .collect();
    json!({
        "id": id, "name": body["name"], "description": body["description"],
        "files": body["files"], "meta": {"i18n": null, "tags": body["meta"]["tags"]},
        "is_active": body["is_active"], "access_grants": grants, "version_id": version,
    })
}

/// The skill without its files, as the list and the single read give it.
fn skill_summary(skill: &Value) -> Value {
    let mut summary = skill.clone();
    summary.as_object_mut().unwrap().remove("files");
    summary
}

fn bearer(request: &Request) -> String {
    request
        .headers
        .get("authorization")
        .and_then(|value| value.to_str().ok())
        .unwrap_or_default()
        .trim_start_matches("Bearer ")
        .to_owned()
}

impl State {
    /// Open WebUI's rule (routers/auths.py `_check_api_key_permission`, with API keys on): a
    /// user that is not an admin needs `features.api_keys` from one of its groups, because the
    /// default user permissions leave it off.
    fn may_make_api_keys(&self, token: &str) -> bool {
        let email = token.trim_start_matches("jwt-");
        let Some(user) = self.users.iter().find(|user| user["email"] == email) else {
            return false;
        };
        user["role"] == "admin"
            || self.members.iter().any(|(group_id, user_id)| {
                user["id"] == user_id.as_str()
                    && self.groups.iter().any(|group| {
                        group["id"] == group_id.as_str()
                            && group["permissions"]["features"]["api_keys"] == true
                    })
            })
    }
}

fn query(request: &Request, key: &str) -> Option<String> {
    request
        .url
        .query_pairs()
        .find(|(name, _)| name == key)
        .map(|(_, value)| value.into_owned())
}

impl Respond for FakeOpenWebUi {
    #[expect(
        clippy::significant_drop_tightening,
        reason = "the fake answers one request at a time, under its lock"
    )]
    fn respond(&self, request: &Request) -> ResponseTemplate {
        let mut state = self.state.lock().unwrap();
        let method = request.method.as_str();
        let path = request.url.path();
        let body: Value = request.body_json().unwrap_or(Value::Null);
        let segments: Vec<&str> = path.trim_matches('/').split('/').collect();

        if method == "POST"
            && let Some(prefix) = &state.refuse
            && path.starts_with(prefix.as_str())
        {
            return reply(500, &json!({"detail": "refused"}));
        }

        match (method, segments.as_slice()) {
            ("GET", ["api", "v1", "users"]) => {
                // Open WebUI matches the query anywhere in the name or the address, and pages by 30.
                let wanted = query(request, "query").unwrap_or_default().to_lowercase();
                let page: u32 = query(request, "page")
                    .and_then(|page| page.parse().ok())
                    .unwrap_or(1);
                let found: Vec<_> = state
                    .users
                    .iter()
                    .filter(|_| page == 1)
                    .filter(|user| {
                        user["email"]
                            .as_str()
                            .unwrap_or_default()
                            .to_lowercase()
                            .contains(&wanted)
                            || user["name"]
                                .as_str()
                                .unwrap_or_default()
                                .to_lowercase()
                                .contains(&wanted)
                    })
                    .map(|user| {
                        let mut user = user.clone();
                        user["group_ids"] = state
                            .members
                            .iter()
                            .filter(|(_, member)| user["id"] == member.as_str())
                            .map(|(group, _)| json!(group))
                            .collect();
                        user
                    })
                    .collect();
                reply(200, &json!({"users": found, "total": found.len()}))
            }
            ("DELETE", ["api", "v1", "users", id]) => {
                state.users.retain(|user| user["id"] != *id);
                state.members.retain(|(_, user)| user != id);
                reply(200, &json!(true))
            }
            ("POST", ["api", "v1", "auths", "add"]) => {
                let user = json!({
                    "id": format!("u{}", state.users.len() + 1),
                    "name": body["name"], "email": body["email"], "role": body["role"],
                    "profile_image_url": body["profile_image_url"],
                });
                state.users.push(user.clone());
                reply(200, &user)
            }
            ("POST", ["api", "v1", "users", id, "update"]) => {
                match state.users.iter().find(|user| user["id"] == *id) {
                    Some(user) => reply(200, &user.clone()),
                    None => not_found(),
                }
            }
            ("POST", ["api", "v1", "auths", "signin"]) => reply(
                200,
                &json!({"token": format!("jwt-{}", body["email"].as_str().unwrap_or_default())}),
            ),
            ("GET" | "POST", ["api", "v1", "auths", "api_key"])
                if !state.may_make_api_keys(&bearer(request)) =>
            {
                reply(
                    403,
                    &json!({"detail": "API key creation is not allowed in the environment."}),
                )
            }
            ("GET", ["api", "v1", "auths", "api_key"]) => {
                reply(404, &json!({"detail": "API key not found"}))
            }
            ("POST", ["api", "v1", "auths", "api_key"]) => {
                let token = bearer(request);
                let account = token
                    .trim_start_matches("jwt-")
                    .trim_end_matches("@service.local");
                reply(200, &json!({"api_key": format!("sk-{account}")}))
            }

            ("GET", ["api", "v1", "groups"]) => {
                let listed: Vec<_> = state
                    .groups
                    .iter()
                    .filter(|group| state.refused_group.as_deref() != group["name"].as_str())
                    .cloned()
                    .collect();
                reply(200, &Value::Array(listed))
            }
            ("POST", ["api", "v1", "groups", "create"])
                if state.refused_group.as_deref() == body["name"].as_str() =>
            {
                reply(500, &json!({"detail": "refused"}))
            }
            ("POST", ["api", "v1", "groups", "create"]) => {
                let group = json!({
                    "id": format!("g{}", state.groups.len() + 1), "name": body["name"],
                    "description": body["description"], "permissions": body["permissions"],
                });
                state.groups.push(group.clone());
                reply(200, &group)
            }
            ("POST", ["api", "v1", "groups", "id", id, "update"]) => {
                match state.groups.iter_mut().find(|group| group["id"] == *id) {
                    Some(group) => {
                        group["name"] = body["name"].clone();
                        group["description"] = body["description"].clone();
                        group["permissions"] = body["permissions"].clone();
                        reply(200, &group.clone())
                    }
                    None => not_found(),
                }
            }
            ("POST", ["api", "v1", "groups", "id", id, "users", "add"]) => {
                for user in body["user_ids"].as_array().cloned().unwrap_or_default() {
                    let member = (id.to_string(), user.as_str().unwrap_or_default().to_owned());
                    if !state.members.contains(&member) {
                        state.members.push(member);
                    }
                }
                match state.groups.iter().find(|group| group["id"] == *id) {
                    Some(group) => reply(200, &group.clone()),
                    None => not_found(),
                }
            }

            ("GET", ["api", "v1", "models", "model"]) => {
                match state.models.get(&query(request, "id").unwrap_or_default()) {
                    Some(model) => reply(200, &model.clone()),
                    None => not_found(),
                }
            }
            ("POST", ["api", "v1", "models", "create"])
            | ("POST", ["api", "v1", "models", "model", "update"]) => {
                let is_update = path.ends_with("/update");
                // routers/models.py: a model's terminal must be one the user may use.
                if let Some(terminal) = body["meta"]["terminalId"].as_str()
                    && !state.terminals.iter().flatten().any(|connection| {
                        connection["id"] == terminal && connection["enabled"] != false
                    })
                {
                    return reply(
                        400,
                        &json!({"detail": "The referenced terminal is missing or inaccessible."}),
                    );
                }
                let id = body["id"].as_str().unwrap_or_default().to_owned();
                let mut saved = body;
                // Open WebUI v0.13.0 sets the grants on a create only; an update keeps them.
                if is_update {
                    saved["access_grants"] = state
                        .models
                        .get(&id)
                        .map_or(json!([]), |old| old["access_grants"].clone());
                }
                state.models.insert(id, saved.clone());
                reply(200, &saved)
            }
            // Admin only, and unlike `GET /api/models` it lists hidden models too.
            ("GET", ["api", "v1", "models", "all"]) => reply(
                200,
                &json!(state.models.values().cloned().collect::<Vec<_>>()),
            ),
            ("POST", ["api", "v1", "models", "model", "delete"]) => {
                let id = body["id"].as_str().unwrap_or_default();
                reply(200, &json!(state.models.remove(id).is_some()))
            }
            ("POST", ["api", "v1", "models", "model", "access", "update"]) => {
                let id = body["id"].as_str().unwrap_or_default();
                match state.models.get_mut(id) {
                    Some(model) => {
                        model["access_grants"] = body["access_grants"].clone();
                        reply(200, &model.clone())
                    }
                    None => not_found(),
                }
            }
            ("GET", ["openai", "config"]) => reply(200, &state.openai_config.clone().unwrap()),
            ("GET", ["api", "models"]) => {
                let data: Vec<_> = state
                    .provider_models
                    .iter()
                    .cloned()
                    .chain(
                        state
                            .models
                            .values()
                            .filter(|model| model["meta"]["hidden"] != true)
                            .map(|model| json!({"id": model["id"], "name": model["name"]})),
                    )
                    .collect();
                reply(200, &json!({"data": data}))
            }

            ("GET", ["api", "v1", "auths", "admin", "config"]) => {
                reply(200, &state.admin_config.clone().unwrap())
            }
            // Like Open WebUI: the body must hold every field, so a missing one is a 422.
            ("POST", ["api", "v1", "auths", "admin", "config"]) => {
                // Open WebUI v0.13.0 changes the MFA settings only for a person's session.
                if [
                    "ENABLE_MFA",
                    "MFA_ALLOW_OAUTH_BYPASS",
                    "MFA_ALLOW_TRUSTED_HEADER_BYPASS",
                ]
                .iter()
                .any(|field| body.get(field).is_some())
                {
                    return reply(
                        403,
                        &json!({"detail": "A human administrator session is required to change MFA settings."}),
                    );
                }
                let held = state.admin_config.as_ref().unwrap().as_object().unwrap();
                match held
                    .keys()
                    .filter(|key| !key.contains("MFA"))
                    .find(|key| body.get(key.as_str()).is_none())
                {
                    Some(key) => reply(422, &json!({"detail": format!("{key} is required")})),
                    None => {
                        for (key, value) in body.as_object().unwrap() {
                            state.admin_config.as_mut().unwrap()[key] = value.clone();
                        }
                        reply(200, &body)
                    }
                }
            }
            ("GET", ["api", "v1", "retrieval", "config"]) => {
                reply(200, &state.retrieval.clone().unwrap())
            }
            // Like Open WebUI: only the fields sent are written.
            ("POST", ["api", "v1", "retrieval", "config", "update"]) => {
                let retrieval = state.retrieval.as_mut().unwrap();
                for (key, value) in body.as_object().unwrap() {
                    retrieval[key] = value.clone();
                }
                reply(200, &retrieval.clone())
            }
            ("GET", ["api", "v1", "chats", "config"]) => {
                reply(200, &state.chats_config.clone().unwrap())
            }
            ("POST", ["api", "v1", "chats", "config"]) => {
                let held = state.chats_config.as_ref().unwrap().as_object().unwrap();
                match held.keys().find(|key| body.get(key.as_str()).is_none()) {
                    Some(key) => reply(422, &json!({"detail": format!("{key} is required")})),
                    None => {
                        state.chats_config = Some(body.clone());
                        reply(200, &body)
                    }
                }
            }
            ("GET", ["api", "v1", "tasks", "config"]) => {
                reply(200, &state.tasks_config.clone().unwrap())
            }
            ("POST", ["api", "v1", "tasks", "config", "update"]) => {
                let held = state.tasks_config.as_ref().unwrap().as_object().unwrap();
                match held.keys().find(|key| body.get(key.as_str()).is_none()) {
                    Some(key) => reply(422, &json!({"detail": format!("{key} is required")})),
                    None => {
                        state.tasks_config = Some(body.clone());
                        reply(200, &body)
                    }
                }
            }

            ("GET", ["api", "v1", "configs", "tool_servers"]) => {
                reply(200, &json!({"TOOL_SERVER_CONNECTIONS": state.connections}))
            }
            ("POST", ["api", "v1", "configs", "tool_servers"]) => {
                state.connections = body["TOOL_SERVER_CONNECTIONS"]
                    .as_array()
                    .cloned()
                    .unwrap_or_default();
                reply(200, &body)
            }

            ("GET", ["api", "v1", "configs", "terminal_servers"]) => reply(
                200,
                &json!({"TERMINAL_SERVER_CONNECTIONS": state.terminals}),
            ),
            // routers/configs.py saves each connection with `model_dump` of a pydantic model, so
            // the fields it has a default for come back filled.
            ("POST", ["api", "v1", "configs", "terminal_servers"]) => {
                let saved: Vec<Value> = body["TERMINAL_SERVER_CONNECTIONS"]
                    .as_array()
                    .cloned()
                    .unwrap_or_default()
                    .into_iter()
                    .map(|mut connection| {
                        let fields = connection.as_object_mut().unwrap();
                        for (name, default) in [
                            ("id", json!("")),
                            ("name", json!("")),
                            ("enabled", json!(true)),
                            ("path", json!("/openapi.json")),
                            ("key", json!("")),
                            ("auth_type", json!("bearer")),
                            ("forward_cookies", json!(false)),
                            ("config", Value::Null),
                            ("server_type", Value::Null),
                            ("policy_id", Value::Null),
                        ] {
                            fields.entry(name).or_insert(default);
                        }
                        connection
                    })
                    .collect();
                state.terminals = Some(saved);
                reply(200, &body)
            }

            ("GET", ["api", "v1", "tools", "id", id]) => match state.tools.get(*id) {
                Some(tool) => reply(200, &tool.clone()),
                None => not_found(),
            },
            ("POST", ["api", "v1", "tools", "create"])
            | ("POST", ["api", "v1", "tools", "id", _, "update"]) => {
                let id = body["id"].as_str().unwrap_or_default().to_owned();
                let mut saved = body;
                // Open WebUI v0.13.0 sets the grants on a create only; an update keeps them.
                if path.ends_with("/update") {
                    saved["access_grants"] = state
                        .tools
                        .get(&id)
                        .map_or(json!([]), |old| old["access_grants"].clone());
                }
                state.tools.insert(id, saved.clone());
                reply(200, &saved)
            }
            ("POST", ["api", "v1", "tools", "id", id, "access", "update"]) => {
                match state.tools.get_mut(*id) {
                    Some(tool) => {
                        tool["access_grants"] = body["access_grants"].clone();
                        reply(200, &tool.clone())
                    }
                    None => not_found(),
                }
            }

            ("GET", ["api", "v1", "functions", "id", id]) => match state.functions.get(*id) {
                Some(function) => reply(200, &function.clone()),
                None => not_found(),
            },
            ("POST", ["api", "v1", "functions", "create"])
            | ("POST", ["api", "v1", "functions", "id", _, "update"]) => {
                let id = body["id"].as_str().unwrap_or_default().to_owned();
                let flags = state
                    .functions
                    .get(&id)
                    .cloned()
                    .unwrap_or_else(|| json!({"is_active": false, "is_global": false}));
                let mut saved = body;
                saved["is_active"] = flags["is_active"].clone();
                saved["is_global"] = flags["is_global"].clone();
                state.functions.insert(id, saved.clone());
                reply(200, &saved)
            }
            ("POST", ["api", "v1", "functions", "id", id, "toggle"]) => {
                if let Some(function) = state.functions.get_mut(*id) {
                    function["is_active"] = json!(function["is_active"] != true);
                }
                reply(200, &json!({}))
            }
            ("POST", ["api", "v1", "functions", "id", id, "toggle", "global"]) => {
                if let Some(function) = state.functions.get_mut(*id) {
                    function["is_global"] = json!(function["is_global"] != true);
                }
                reply(200, &json!({}))
            }

            // routers/skills.py. The list leaves the files out, the export has them, and a write
            // that changes the files must name the version it read.
            ("GET", ["api", "v1", "skills"]) => {
                let listed: Vec<_> = state.skills.values().map(skill_summary).collect();
                reply(200, &Value::Array(listed))
            }
            ("GET", ["api", "v1", "skills", "export"]) => {
                match query(request, "ids").and_then(|id| state.skills.get(&id)) {
                    Some(skill) => {
                        let mut exported = skill.clone();
                        exported.as_object_mut().unwrap().remove("version_id");
                        exported.as_object_mut().unwrap().remove("access_grants");
                        reply(200, &exported)
                    }
                    None => not_found(),
                }
            }
            ("GET", ["api", "v1", "skills", "id", id]) => match state.skills.get(*id) {
                Some(skill) => reply(200, &skill_summary(skill)),
                None => not_found(),
            },
            ("POST", ["api", "v1", "skills", "create"]) => {
                let id = body["id"].as_str().unwrap_or_default().to_owned();
                if id.is_empty()
                    || !id
                        .chars()
                        .all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || "-_".contains(c))
                {
                    return reply(400, &json!({"detail": "[ERROR: Invalid skill ID]"}));
                }
                if state.skills.contains_key(&id) {
                    return reply(
                        400,
                        &json!({"detail": "Uh-oh! This id is already registered."}),
                    );
                }
                if state
                    .skills
                    .values()
                    .any(|skill| skill["name"] == body["name"])
                {
                    return reply(
                        409,
                        &json!({"detail": "A skill with this name already exists"}),
                    );
                }
                let skill = saved_skill(&id, &body, "v1");
                state.skills.insert(id, skill.clone());
                reply(200, &skill_summary(&skill))
            }
            ("POST", ["api", "v1", "skills", "id", id, "update"]) => {
                let Some(old) = state.skills.get(*id) else {
                    return not_found();
                };
                let Some(expected) = body["expected_version_id"].as_str() else {
                    return reply(
                        400,
                        &json!({"detail": "expected_version_id is required for file updates"}),
                    );
                };
                if old["version_id"] != expected {
                    return reply(
                        409,
                        &json!({"detail": {"code": "version_conflict", "current_version_id": old["version_id"]}}),
                    );
                }
                let next = format!(
                    "v{}",
                    old["version_id"].as_str().unwrap()[1..]
                        .parse::<u32>()
                        .unwrap()
                        + 1
                );
                // Open WebUI v0.13.0 sets the grants on a create only; an update keeps them.
                let mut kept = body;
                kept["access_grants"] = old["access_grants"].clone();
                let skill = saved_skill(id, &kept, &next);
                state.skills.insert((*id).to_owned(), skill.clone());
                reply(200, &skill_summary(&skill))
            }
            ("POST", ["api", "v1", "skills", "id", id, "access", "update"]) => {
                let Some(old) = state.skills.get(*id) else {
                    return not_found();
                };
                let mut next =
                    saved_skill(id, &json!({"access_grants": body["access_grants"]}), "");
                for key in [
                    "name",
                    "description",
                    "files",
                    "meta",
                    "is_active",
                    "version_id",
                ] {
                    next[key] = old[key].clone();
                }
                state.skills.insert((*id).to_owned(), next.clone());
                reply(200, &skill_summary(&next))
            }
            ("DELETE", ["api", "v1", "skills", "id", id, "delete"]) => {
                state.skills.remove(*id);
                reply(200, &json!(true))
            }

            _ => reply(
                404,
                &json!({"detail": format!("the fake has no {method} {path}")}),
            ),
        }
    }
}
