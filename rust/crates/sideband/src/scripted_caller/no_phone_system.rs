use std::collections::BTreeSet;

use async_trait::async_trait;

use crate::phone_system::PhoneSystem;

/// A test call is put through by closing its session, so the program needs no phone system.
#[derive(Debug)]
pub struct NoPhoneSystem;

#[async_trait]
impl PhoneSystem for NoPhoneSystem {
    async fn blind_transfer(&self, _goto_call_id: &str, _dial: &str) -> Result<(), String> {
        Err("a test call has no phone system".into())
    }

    async fn extension_numbers(&self) -> Result<BTreeSet<String>, String> {
        Err("a test call has no phone system".into())
    }
}
