//! Serves the public and the private routes until the program is told to stop, and then waits
//! for the live work (a phone call, an answer being written) to end.

use std::io;
use std::time::Duration;

use hub_host::HostContext;
use tokio::net::TcpListener;
use tokio::time::timeout;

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
    pub async fn run(self, hub: Hub) -> io::Result<()> {
        let serve = |listener: TcpListener, routes: axum::Router| {
            let ctx = self.ctx.clone();
            async move {
                let result = axum::serve(listener, routes)
                    .with_graceful_shutdown(ctx.shutdown.clone().cancelled_owned())
                    .await;
                // One listener gone means the program is not whole: stop the other too.
                ctx.shutdown.cancel();
                result
            }
        };
        let (public, private) = tokio::join!(
            serve(self.public, hub.public()),
            serve(self.private, hub.private()),
        );

        self.ctx.tracker.close();
        if timeout(self.drain, self.ctx.tracker.wait()).await.is_err() {
            tracing::warn!(
                seconds = self.drain.as_secs(),
                "live calls and answers were cut at the end of the drain"
            );
        }
        public.and(private)
    }
}
