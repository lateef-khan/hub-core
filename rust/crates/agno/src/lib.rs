//! Agno SDK: runs an agent or a workflow of the Hub's AgentOS by its entry name, in a session,
//! and signs each call with the program's own key.
//!
//! ```no_run
//! # async fn demo() -> Result<(), agno::Error> {
//! use std::time::Duration;
//! use agno::models::{RunOptions, Session};
//! use agno::{AgnoClient, RunKey};
//! use secrecy::SecretString;
//!
//! let key = RunKey::from_pem(&SecretString::from(std::env::var("KEY").unwrap()))?;
//! let client = AgnoClient::new("http://agno:7777".parse().unwrap(), key);
//! let session = Session::start("chatwoot:12");
//! let answer = client
//!     .agents()
//!     .run("helper", &session, "Do you have a console for the X100?", RunOptions::default(), None, Duration::from_secs(120))
//!     .await?;
//! client.sessions().delete(&session).await?;
//! # let _ = answer;
//! # Ok(())
//! # }
//! ```

mod agents;
mod agno_client;
mod error;
pub mod models;
mod run_key;
mod runs;
mod sessions;
mod workflows;

pub use agents::Agents;
pub use agno_client::AgnoClient;
pub use error::Error;
pub use run_key::RunKey;
pub use sessions::Sessions;
pub use workflows::Workflows;
