//! GoTo SDK: one client, one group of calls per kind of thing GoTo holds.
//!
//! ```no_run
//! # async fn demo() -> Result<(), goto::Error> {
//! use goto::{GoToClient, GoToCredentials};
//! use secrecy::SecretString;
//!
//! let client = GoToClient::new(GoToCredentials {
//!     client_id: "client id".into(),
//!     client_secret: SecretString::from("client secret"),
//!     pat: SecretString::from("personal access token"),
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
mod contact_center;
mod endpoints;
mod error;
mod go_to_client;
mod go_to_credentials;
pub mod models;
mod page;
mod subscriptions;
mod users;
mod utils;
mod voice_admin;
mod web_calls;

pub use call_reports::{CallReports, SummaryFilters};
pub use channels::Channels;
pub use contact_center::ContactCenter;
pub use endpoints::Endpoints;
pub use error::Error;
pub use go_to_client::GoToClient;
pub use go_to_credentials::GoToCredentials;
pub use subscriptions::Subscriptions;
pub use users::Users;
pub use utils::dial_string;
pub use voice_admin::VoiceAdmin;
pub use web_calls::WebCalls;
