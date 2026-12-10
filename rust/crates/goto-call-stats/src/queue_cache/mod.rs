//! The queues each finished call went through, and the rings its agents missed, kept in the
//! feature's own database. A call's detailed report never changes once the call ends, so a call
//! read once is never read again.
//! The table is in `migrations/`; sqlx checks each query against it when the crate is built,
//! from the query data in `.sqlx/`.

mod cache_error;
mod missed_ring;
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
pub(crate) use missed_ring::MissedRing;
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

    /// Makes the tables that are not there yet.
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

    /// The missed rings of each call of `ids` the cache holds; a call it does not hold is left
    /// out.
    pub(crate) async fn missed_rings(
        &self,
        ids: &[String],
    ) -> Result<HashMap<String, Vec<MissedRing>>, CacheError> {
        let rows = sqlx::query!(
            r#"SELECT call_id, missed AS "missed: Json<Vec<MissedRing>>"
               FROM call_rings WHERE call_id = ANY($1)"#,
            ids
        )
        .fetch_all(&self.pool)
        .await?;
        Ok(rows
            .into_iter()
            .map(|row| (row.call_id, row.missed.0))
            .collect())
    }

    /// Keeps the missed rings of one finished queue call, none when every ring was answered.
    pub(crate) async fn keep_missed_rings(
        &self,
        id: &str,
        created: DateTime<Utc>,
        missed: &[MissedRing],
    ) -> Result<(), CacheError> {
        sqlx::query!(
            "INSERT INTO call_rings (call_id, call_created, missed) VALUES ($1, $2, $3)
             ON CONFLICT (call_id) DO NOTHING",
            id,
            created,
            Json(missed) as _
        )
        .execute(&self.pool)
        .await?;
        Ok(())
    }

    /// Deletes the calls that started before `cutoff`; gives how many rows.
    pub async fn forget_before(&self, cutoff: DateTime<Utc>) -> Result<u64, CacheError> {
        let queues = sqlx::query!("DELETE FROM call_queues WHERE call_created < $1", cutoff)
            .execute(&self.pool)
            .await?;
        let rings = sqlx::query!("DELETE FROM call_rings WHERE call_created < $1", cutoff)
            .execute(&self.pool)
            .await?;
        Ok(queues.rows_affected() + rings.rows_affected())
    }
}
