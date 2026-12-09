//! The queues each finished call went through, kept in the feature's own database. A call's
//! detailed report never changes once the call ends, so a call read once is never read again.
//! The table is in `migrations/`; sqlx checks each query against it when the crate is built,
//! from the query data in `.sqlx/`.

mod cache_error;
mod queue_visit;

use std::collections::HashMap;
use std::str::FromStr;
use std::time::Duration;

use chrono::{DateTime, Utc};
use secrecy::{ExposeSecret, SecretString};
use sqlx::PgPool;
use sqlx::postgres::{PgConnectOptions, PgPoolOptions};
use sqlx::types::Json;

pub use cache_error::CacheError;
pub(crate) use queue_visit::QueueVisit;

/// How long a connection is waited for before the tool goes on without the cache.
const WAIT: Duration = Duration::from_secs(5);

/// The cache in the shared Postgres. The database is on the stack's own network, so the
/// connection is not encrypted.
#[derive(Debug, Clone)]
pub struct QueueCache {
    pool: PgPool,
}

impl QueueCache {
    /// A cache at `url`. Nothing connects until the first use.
    pub fn new(url: &SecretString) -> Result<Self, CacheError> {
        let options = PgConnectOptions::from_str(url.expose_secret())?;
        Ok(Self {
            pool: PgPoolOptions::new()
                .max_connections(4)
                .acquire_timeout(WAIT)
                .connect_lazy_with(options),
        })
    }

    /// Makes the table when it is not there yet.
    pub async fn make_tables(&self) -> Result<(), CacheError> {
        sqlx::migrate!().run(&self.pool).await?;
        Ok(())
    }

    /// The queues of each call of `ids` the cache holds; a call it does not hold is left out.
    pub(crate) async fn visits(
        &self,
        ids: &[String],
    ) -> Result<HashMap<String, Vec<QueueVisit>>, CacheError> {
        let rows = sqlx::query!(
            r#"SELECT call_id, queues AS "queues: Json<Vec<QueueVisit>>"
               FROM call_queues WHERE call_id = ANY($1)"#,
            ids
        )
        .fetch_all(&self.pool)
        .await?;
        Ok(rows
            .into_iter()
            .map(|row| (row.call_id, row.queues.0))
            .collect())
    }

    /// Keeps the queues of one finished call.
    pub(crate) async fn keep(
        &self,
        id: &str,
        created: DateTime<Utc>,
        visits: &[QueueVisit],
    ) -> Result<(), CacheError> {
        sqlx::query!(
            "INSERT INTO call_queues (call_id, call_created, queues) VALUES ($1, $2, $3)
             ON CONFLICT (call_id) DO NOTHING",
            id,
            created,
            Json(visits) as _
        )
        .execute(&self.pool)
        .await?;
        Ok(())
    }

    /// Deletes the calls that started before `cutoff`; gives how many.
    pub async fn forget_before(&self, cutoff: DateTime<Utc>) -> Result<u64, CacheError> {
        let done = sqlx::query!("DELETE FROM call_queues WHERE call_created < $1", cutoff)
            .execute(&self.pool)
            .await?;
        Ok(done.rows_affected())
    }
}
