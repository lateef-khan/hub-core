//! Serves the public and the private routes until the program is told to stop, and then waits
//! for the live work (a phone call, an answer being written) to end.

use std::io;
use std::time::Duration;

use hub_host::HostContext;
use tokio::net::TcpListener;
use tokio::time::timeout;
use tokio_util::sync::CancellationToken;

use crate::hub::Hub;

#[derive(Debug)]
pub struct Serve {
    ctx: HostContext,
    drain: Duration,
    public: TcpListener,
    private: TcpListener,
}

impl Serve {
    pub fn new(
        ctx: HostContext,
        drain: Duration,
        public: TcpListener,
        private: TcpListener,
    ) -> Self {
        Self {
            ctx,
            drain,
            public,
            private,
        }
    }

    /// Returns when `ctx.shutdown` is cancelled and the drain is over, or when a listener fails.
    /// Both ports keep answering through the drain: a live call still needs its tools.
    pub async fn run(self, hub: Hub) -> io::Result<()> {
        let Self {
            ctx,
            drain,
            public,
            private,
        } = self;
        let stop_serving = CancellationToken::new();
        let serve = |listener: TcpListener, routes: axum::Router| {
            let ctx = ctx.clone();
            let stop_serving = stop_serving.clone();
            async move {
                let result = axum::serve(listener, routes)
                    .with_graceful_shutdown(stop_serving.cancelled_owned())
                    .await;
                // One listener gone means the program is not whole: stop the other too.
                ctx.shutdown.cancel();
                result
            }
        };
        let drain = async {
            ctx.shutdown.cancelled().await;
            ctx.tracker.close();
            if timeout(drain, ctx.tracker.wait()).await.is_err() {
                tracing::warn!(
                    seconds = drain.as_secs(),
                    "live calls and answers were cut at the end of the drain"
                );
            }
            stop_serving.cancel();
        };
        let (public, private, ()) = tokio::join!(
            serve(public, hub.public()),
            serve(private, hub.private()),
            drain,
        );
        public.and(private)
    }
}
