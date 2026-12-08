use std::sync::Arc;

use calls::settings::GoToSettings;
use calls::system_clock;
use goto::GoToClient;
use hub_host::{FeatureNote, HostContext, Job, Mount, StartError};
use hub_mcp::HttpOptions;

use crate::keeper::Keeper;
use crate::queue_cache::QueueCache;
use crate::server::router;
use crate::settings::Settings;
use crate::stats::Stats;

/// GoTo call stats as a feature of the hub program.
#[derive(Debug)]
pub struct GoToCallStatsFeature;

impl GoToCallStatsFeature {
    /// The MCP endpoint is `/mcp` on the public routes, so a person's Claude reaches it through
    /// the tunnel; the bearer token is its proof. Off without the token, the host names or the
    /// GoTo key.
    pub async fn start(_ctx: &HostContext) -> Result<Mount, StartError> {
        let settings = Settings::load()?;
        let goto_settings = GoToSettings::load()?;
        let cache = settings
            .database_url
            .as_ref()
            .map(QueueCache::new)
            .transpose()
            .map_err(|error| {
                StartError::Off(format!(
                    "OPENWEBUI_GOTO_CALL_STATS_DATABASE_URL is not valid: {error}"
                ))
            })?;
        if let Some(cache) = &cache
            && let Err(error) = cache.make_tables().await
        {
            // The tools still answer without the cache; the job makes the table once it can.
            tracing::warn!(%error, "the queue cache's table could not be made yet");
        }

        let goto = GoToClient::new(goto_settings.credentials());
        let clock = system_clock();
        let stats = Arc::new(Stats::new(
            goto.clone(),
            cache.clone(),
            settings.zone(),
            clock.clone(),
        ));
        let note = FeatureNote::default();
        let keeper = Arc::new(Keeper {
            goto,
            stats: stats.clone(),
            cache,
            note: note.clone(),
            clock,
        });
        let options = HttpOptions {
            allowed_hosts: settings.allowed_hosts(),
            token: Some(settings.token),
        };
        Ok(Mount {
            public: Some(router(stats, options)),
            jobs: vec![Job::forever("queue-cache", move || {
                let keeper = keeper.clone();
                async move { keeper.run().await }
            })],
            note,
            ..Mount::default()
        })
    }
}
