use async_trait::async_trait;

use crate::call::{Leg, LegError};
use crate::live::{ClientEvent, Outbox};

/// A test call has no phone line: ending the session is the hang-up, and the transfer, which
/// ends the caller's leg on a real line, ends the session too.
#[derive(Debug)]
pub struct DirectLeg {
    pub outbox: Outbox,
}

#[async_trait]
impl Leg for DirectLeg {
    async fn hang_up(&self) -> Result<(), LegError> {
        self.outbox.send(&ClientEvent::SessionClose);
        Ok(())
    }

    fn ends_on_transfer(&self) -> bool {
        true
    }

    async fn transfer(&self, _extension: &str) -> Result<(), LegError> {
        self.outbox.send(&ClientEvent::SessionClose);
        Ok(())
    }
}
