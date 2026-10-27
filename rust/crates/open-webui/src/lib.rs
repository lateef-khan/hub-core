//! Open WebUI SDK: one client, one group of calls per kind of thing Open WebUI holds, and the
//! live socket that carries a model's answer.
//!
//! ```no_run
//! # async fn demo() -> Result<(), open_webui::Error> {
//! use std::time::Duration;
//! use open_webui::OpenWebUiClient;
//! use secrecy::SecretString;
//!
//! let client = OpenWebUiClient::new(
//!     "http://localhost:3080".parse().unwrap(),
//!     SecretString::from("sk-api-key"),
//! );
//! let chat = client.chats().create("chatwoot:12", vec![]).await?;
//! let answer = client
//!     .completions()
//!     .ask(&chat, "guest", "Do you have a console for the X100?", None, Duration::from_secs(120))
//!     .await?;
//! # let _ = answer;
//! # Ok(())
//! # }
//! ```

mod admin_settings;
mod auths;
mod chats;
mod completions;
mod error;
mod functions;
mod groups;
mod model_records;
pub mod models;
mod open_web_ui_client;
mod openai_connections;
mod skills;
mod socket;
mod terminal_servers;
mod tool_servers;
mod users;

pub use admin_settings::AdminSettings;
pub use auths::Auths;
pub use chats::Chats;
pub use completions::Completions;
pub use error::Error;
pub use functions::Functions;
pub use groups::Groups;
pub use model_records::Models;
pub use open_web_ui_client::OpenWebUiClient;
pub use openai_connections::OpenAiConnections;
pub use skills::Skills;
pub use terminal_servers::TerminalServers;
pub use tool_servers::ToolServers;
pub use users::Users;
