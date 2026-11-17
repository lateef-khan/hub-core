use clap::Subcommand;

#[derive(Debug, Clone, Copy, Subcommand)]
pub enum Command {
    /// Run the features: the chats, phone, knowledge search, the call log and staff sign-in.
    Serve,
    /// Make Open WebUI match the company's agents file, and print the new API keys as KEY=value.
    Setup,
    /// Ask a running `serve` on this machine how it is; the exit code says whether it answers.
    Health,
}
