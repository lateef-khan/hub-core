//! Puts the features together: the host that starts them, and the two sets of routes.
//!
//! The public routes are for the tunnel: only routes that carry their own proof (a signature, a
//! secret in the path, a staff sign-in, a host name only Cloudflare Access lets through) are on
//! them. The private routes have no password and are for the containers on the edge network, so
//! the tunnel must never reach them.

use axum::Json;
use axum::Router;
use axum::extract::State;
use axum::routing::get;
use hub_host::{Health, HealthReport, Host, HostContext};
use tower_http::catch_panic::CatchPanicLayer;

use crate::chat_sweep::{AgnoCleaner, ChatSweep};
use crate::settings::HubSettings;

mod features;
mod wiring;

use wiring::Wiring;

#[derive(Debug)]
pub struct Hub {
    public: Router,
    private: Router,
}

impl Hub {
    /// Starts every feature in the background and builds the routes. A feature that is off,
    /// or that cannot start yet, answers from its place in the routes until it can.
    pub fn start(settings: &HubSettings, ctx: &HostContext) -> Self {
        let host = Host::new(ctx.clone());

        let open_webui = settings.open_webui();
        match &open_webui {
            Ok(client) => {
                host.run_job(
                    "hub",
                    ChatSweep::new(client.clone(), host.chat_rules()).job(),
                );
            }
            Err(error) => tracing::info!(%error, "the chat sweep is off"),
        }
        let agno = settings.agno();
        if let Ok(client) = &agno {
            host.run_job(
                "agno",
                ChatSweep::new(AgnoCleaner::new(client.clone()), host.chat_rules()).job(),
            );
        }

        let mut wiring = Wiring {
            host: &host,
            public: Router::new(),
            private: Router::new()
                .route("/health", get(health))
                .with_state(host.health()),
        };
        features::kb(&mut wiring, ctx);
        features::clock(&mut wiring, ctx);
        features::desk(&mut wiring, ctx);
        features::calls(&mut wiring, ctx);
        features::goto_mcp(&mut wiring, ctx);
        features::chat(&mut wiring, ctx, &open_webui, &agno);
        features::phone(&mut wiring, ctx, &open_webui, &agno);
        Self {
            public: wiring.public,
            private: wiring.private,
        }
    }

    /// The routes for the port the tunnel reaches.
    pub fn public(&self) -> Router {
        self.public
            .clone()
            .layer(CatchPanicLayer::new())
            .layer(hub_settings::telemetry::http_trace())
    }

    /// The routes for the port only the containers reach.
    pub fn private(&self) -> Router {
        self.private
            .clone()
            .layer(CatchPanicLayer::new())
            .layer(hub_settings::telemetry::http_trace())
    }
}

/// Always 200 while the program runs, so one feature that is off does not make the container
/// unhealthy. The body says which part is in which state.
async fn health(State(health): State<Health>) -> Json<HealthReport> {
    Json(health.report())
}
