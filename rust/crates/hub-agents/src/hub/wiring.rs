use axum::Router;
use axum::http::StatusCode;
use hub_host::{FeatureSlot, Host};

use crate::settings::HubSettings;

/// The routes as they are put together, and the places the features' routers will fill.
pub(super) struct Wiring<'a> {
    pub(super) host: &'a Host,
    pub(super) settings: &'a HubSettings,
    pub(super) public: Router,
    pub(super) private: Router,
}

impl Wiring<'_> {
    /// Whether the feature is to run. One kept off in `OPENWEBUI_HUB_OFF` is named in `/health`.
    pub(super) fn is_on(&self, feature: &str) -> bool {
        if self.settings.keeps_off(feature) {
            self.host
                .disable(feature, "it is listed in OPENWEBUI_HUB_OFF");
            return false;
        }
        true
    }

    /// Everything under `/<prefix>` on the private port goes to the feature.
    pub(super) fn private_under(&mut self, feature: &'static str, prefix: &str) -> FeatureSlot {
        let slot = FeatureSlot::new(feature, StatusCode::SERVICE_UNAVAILABLE);
        self.private = std::mem::take(&mut self.private).nest_service(prefix, slot.clone());
        slot
    }
}
