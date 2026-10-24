//! GoTo SDK: one client, one group of calls per kind of thing GoTo holds.
//!
//! ```no_run
//! # async fn demo() -> Result<(), goto::Error> {
//! use goto::{GoToClient, GoToCredentials, Secret};
//!
//! let client = GoToClient::new(GoToCredentials {
//!     client_id: "client id".into(),
//!     client_secret: Secret::new("client secret"),
//!     pat: Secret::new("personal access token"),
//!     account_key: Some("1234567890123456789".into()),
//! });
//! let extensions = client.voice_admin().extension_numbers().await?;
//! # let _ = extensions;
//! # Ok(())
//! # }
//! ```

mod auth;
mod call_reports;
mod channels;
mod client;
mod credentials;
mod endpoints;
mod error;
pub mod models;
mod secret;
mod subscriptions;
mod users;
mod utils;
mod voice_admin;
mod web_calls;

pub use call_reports::CallReports;
pub use channels::Channels;
pub use client::GoToClient;
pub use credentials::GoToCredentials;
pub use endpoints::Endpoints;
pub use error::Error;
pub use secret::Secret;
pub use subscriptions::Subscriptions;
pub use users::Users;
pub use utils::{dial_string, report_event_call_id};
pub use voice_admin::VoiceAdmin;
pub use web_calls::WebCalls;
