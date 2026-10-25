//! The wire structs and results: what Open WebUI sends and takes, and what the SDK hands back.

mod access_grant;
mod answer;
mod chat_ref;
mod chat_summary;
mod feature_permissions;
mod group;
mod group_permissions;
mod model_info;
mod model_spec;
mod seed_message;
mod seed_role;
mod tool_server_config;
mod tool_server_connection;
mod tool_server_info;
mod tool_started;
mod user;

pub use access_grant::AccessGrant;
pub use answer::Answer;
pub use chat_ref::ChatRef;
pub use chat_summary::ChatSummary;
pub use feature_permissions::FeaturePermissions;
pub use group::Group;
pub use group_permissions::GroupPermissions;
pub use model_info::ModelInfo;
pub use model_spec::ModelSpec;
pub use seed_message::SeedMessage;
pub use seed_role::SeedRole;
pub use tool_server_config::ToolServerConfig;
pub use tool_server_connection::ToolServerConnection;
pub use tool_server_info::ToolServerInfo;
pub use tool_started::ToolStarted;
pub use user::User;
