use clap::Subcommand;

#[derive(Debug, Clone, Subcommand)]
pub enum Command {
    /// Run the features: the chats, phone, knowledge search, the call log and staff sign-in.
    Serve,
    /// Make Open WebUI match the company's agents file, and print the new API keys as KEY=value.
    Setup,
    /// Print `<agent> <variable>` for each agent in the agents file that sends its own value of an
    /// `agent_headers` header named NAME, or of any such header without NAME. Reads the file only.
    AgentKeys {
        /// The start of the variable names, as `agent_headers` gives it.
        name: Option<String>,
    },
    /// Ask a running `serve` on this machine how it is; the exit code says whether it answers.
    Health,
}
