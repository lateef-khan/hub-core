//! The host of the Hub's program. A feature is started by name, may be off or fail to start, and
//! gives the host routes, background jobs and chat rules. One feature that is off, fails or
//! panics never stops the others: a failed start and a failed job are tried again with a growing
//! wait, and `/health` says what state each one is in.

mod chat_rule;
mod chat_rules;
mod feature_note;
mod feature_slot;
mod health;
mod host;
mod host_context;
mod job;
mod job_kind;
mod mount;
mod shutdown;
mod start_error;
mod supervisor;
mod utils;

pub use chat_rule::ChatRule;
pub use chat_rules::ChatRules;
pub use feature_note::FeatureNote;
pub use feature_slot::FeatureSlot;
pub use health::{
    FeatureState, FeatureStatus, Health, HealthReport, JobState, JobStatus, OverallStatus,
};
pub use host::Host;
pub use host_context::HostContext;
pub use job::Job;
pub use job_kind::JobKind;
pub use mount::Mount;
pub use shutdown::Shutdown;
pub use start_error::StartError;
