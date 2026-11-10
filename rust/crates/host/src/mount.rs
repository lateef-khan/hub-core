use axum::Router;

use crate::{ChatRule, Job};

/// What a feature that started gives the host.
#[derive(Debug, Default)]
pub struct Mount {
    /// Routes for the port the tunnel reaches.
    pub public: Option<Router>,
    /// Routes for the port only the containers reach.
    pub private: Option<Router>,
    /// Background loops the host supervises.
    pub jobs: Vec<Job>,
    /// The chats of this feature that the one chat sweep deletes when idle.
    pub chat_rules: Vec<ChatRule>,
    /// A line `/health` shows beside the running feature, such as which optional setting is on.
    /// It holds variable names, never a secret value.
    pub note: Option<String>,
}
