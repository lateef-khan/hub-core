/// The variable that holds an agent's own value of an `agent_headers` header: `<name>_<AGENT>`,
/// the agent id in upper case with `-` as `_`.
pub fn agent_key_name(name: &str, agent: &str) -> String {
    format!("{name}_{}", agent.to_ascii_uppercase().replace('-', "_"))
}
