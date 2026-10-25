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

    /// Everything under `/<prefix>` on the public port goes to the feature. The public port says
    /// nothing about what is off, so a feature not yet started answers 404.
    pub(super) fn public_under(&mut self, feature: &'static str, prefix: &str) -> FeatureSlot {
        let slot = FeatureSlot::new(feature, StatusCode::NOT_FOUND);
        self.public = std::mem::take(&mut self.public).nest_service(prefix, slot.clone());
        slot
    }

    /// The exact paths on the public port go to the feature, which keeps the whole path.
    pub(super) fn public_at(&mut self, feature: &'static str, paths: &[&str]) -> FeatureSlot {
        let slot = FeatureSlot::new(feature, StatusCode::NOT_FOUND);
        for path in paths {
            self.public = std::mem::take(&mut self.public).route_service(path, slot.clone());
        }
        slot
    }
}
