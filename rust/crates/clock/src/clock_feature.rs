use hub_host::{HostContext, Mount, StartError};

use crate::router;

/// The clock tool as a feature of the hub program. It has no settings and is always on.
#[derive(Debug)]
pub struct ClockFeature;

impl ClockFeature {
    /// `POST /open_now` on the private routes: only Open WebUI reaches it.
    pub async fn start(_ctx: &HostContext) -> Result<Mount, StartError> {
        Ok(Mount {
            private: Some(router()),
            ..Mount::default()
        })
    }
}
