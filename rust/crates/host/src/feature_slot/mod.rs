//! A place in the routes for a feature that may not have started yet.
//!
//! An axum router cannot change once it serves, so each feature gets a slot at its path. The
//! slot answers a fixed status until the feature's router is set, and then hands every request
//! to that router.

use std::convert::Infallible;
use std::future::{Future, ready};
use std::pin::Pin;
use std::sync::{Arc, PoisonError, RwLock};
use std::task::{Context, Poll};

use axum::Router;
use axum::body::Body;
use axum::http::{Request, StatusCode};
use axum::response::{IntoResponse, Response};
use tower::{Service, ServiceExt};
use tracing::Instrument;

#[derive(Debug, Clone)]
pub struct FeatureSlot {
    feature: &'static str,
    until_started: StatusCode,
    router: Arc<RwLock<Option<Router>>>,
}

impl FeatureSlot {
    /// A slot that answers `until_started` while its feature has no router. The private port
    /// uses 503 (come back later), the public port 404 (it says nothing about what is off).
    pub fn new(feature: &'static str, until_started: StatusCode) -> Self {
        Self {
            feature,
            until_started,
            router: Arc::default(),
        }
    }

    pub fn set(&self, router: Router) {
        *self.router.write().unwrap_or_else(PoisonError::into_inner) = Some(router);
    }
}

impl Service<Request<Body>> for FeatureSlot {
    type Response = Response;
    type Error = Infallible;
    type Future = Pin<Box<dyn Future<Output = Result<Response, Infallible>> + Send>>;

    fn poll_ready(&mut self, _: &mut Context<'_>) -> Poll<Result<(), Infallible>> {
        Poll::Ready(Ok(()))
    }

    fn call(&mut self, request: Request<Body>) -> Self::Future {
        let router = self
            .router
            .read()
            .unwrap_or_else(PoisonError::into_inner)
            .clone();
        match router {
            Some(router) => {
                let span = tracing::info_span!("feature", name = self.feature);
                Box::pin(async move { router.oneshot(request).await }.instrument(span))
            }
            None => Box::pin(ready(Ok(self.until_started.into_response()))),
        }
    }
}

#[cfg(test)]
mod tests;
