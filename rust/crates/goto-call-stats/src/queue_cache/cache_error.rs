/// Why the queue cache did not answer.
#[derive(Debug, thiserror::Error)]
pub enum CacheError {
    #[error("the cache database refused or could not be reached: {0}")]
    Database(#[from] sqlx::Error),
    #[error("the cache database's table could not be made: {0}")]
    Schema(#[from] sqlx::migrate::MigrateError),
}
