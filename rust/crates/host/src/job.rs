use std::fmt;
use std::future::Future;
use std::pin::Pin;
use std::sync::Arc;

use crate::JobKind;

type Run = Arc<dyn Fn() -> Pin<Box<dyn Future<Output = ()> + Send>> + Send + Sync>;

/// A background task a feature gives the host. The host runs it, and runs it again when it
/// panics, so `run` must be safe to start over.
#[derive(Clone)]
pub struct Job {
    name: &'static str,
    kind: JobKind,
    run: Run,
}

impl Job {
    pub fn forever<F, Fut>(name: &'static str, run: F) -> Self
    where
        F: Fn() -> Fut + Send + Sync + 'static,
        Fut: Future<Output = ()> + Send + 'static,
    {
        Self::new(name, JobKind::Forever, run)
    }

    pub fn once<F, Fut>(name: &'static str, run: F) -> Self
    where
        F: Fn() -> Fut + Send + Sync + 'static,
        Fut: Future<Output = ()> + Send + 'static,
    {
        Self::new(name, JobKind::Once, run)
    }

    fn new<F, Fut>(name: &'static str, kind: JobKind, run: F) -> Self
    where
        F: Fn() -> Fut + Send + Sync + 'static,
        Fut: Future<Output = ()> + Send + 'static,
    {
        Self {
            name,
            kind,
            run: Arc::new(move || Box::pin(run())),
        }
    }

    pub fn name(&self) -> &'static str {
        self.name
    }

    pub fn kind(&self) -> JobKind {
        self.kind
    }

    /// A new run of the job.
    pub fn start(&self) -> Pin<Box<dyn Future<Output = ()> + Send>> {
        (self.run)()
    }
}

impl fmt::Debug for Job {
    fn fmt(&self, formatter: &mut fmt::Formatter<'_>) -> fmt::Result {
        formatter
            .debug_struct("Job")
            .field("name", &self.name)
            .field("kind", &self.kind)
            .finish_non_exhaustive()
    }
}
