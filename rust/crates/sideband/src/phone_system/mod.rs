//! The phone system the calls are put through to.

mod goto_phone_system;

use std::collections::BTreeSet;

use async_trait::async_trait;

pub use goto_phone_system::GoToPhoneSystem;

/// What the program asks of the phone system. A trait, so the tests can stand in for GoTo.
#[async_trait]
pub trait PhoneSystem: Send + Sync + 'static {
    /// Hands the web call `goto_call_id` to `dial` (an extension). The phone system takes even
    /// an extension it does not have, so an `Ok` does not mean anyone answers.
    async fn blind_transfer(&self, goto_call_id: &str, dial: &str) -> Result<(), String>;

    /// Every extension the phone system has.
    async fn extension_numbers(&self) -> Result<BTreeSet<String>, String>;
}
