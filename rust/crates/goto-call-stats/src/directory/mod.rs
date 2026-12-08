//! The phone directory: staff lines, company numbers and call queues, read whole and kept for an
//! hour in this program's memory, like the call log's staff list.

use std::collections::HashMap;
use std::sync::Arc;
use std::time::Duration;

use goto::GoToClient;
use itertools::Itertools;
use moka::future::Cache;

use crate::limiter::Limiter;
use crate::tools::{CompanyLine, PhoneDirectory, QueueLine, StaffLine};

const KEPT_FOR: Duration = Duration::from_secs(3600);

#[derive(Debug)]
pub(crate) struct Directory {
    goto: GoToClient,
    limiter: Arc<Limiter>,
    /// One entry: a burst of callers waits for one read, and a failed read keeps nothing.
    kept: Cache<(), Arc<PhoneDirectory>>,
}

impl Directory {
    pub(crate) fn new(goto: GoToClient, limiter: Arc<Limiter>) -> Self {
        Self {
            goto,
            limiter,
            kept: Cache::builder()
                .max_capacity(1)
                .time_to_live(KEPT_FOR)
                .build(),
        }
    }

    pub(crate) async fn get(&self) -> Result<Arc<PhoneDirectory>, Arc<goto::Error>> {
        self.kept
            .try_get_with((), async { self.read().await.map(Arc::new) })
            .await
    }

    async fn read(&self) -> Result<PhoneDirectory, goto::Error> {
        self.limiter.until_ready().await;
        let owners = self.goto.users().line_owners().await?;
        self.limiter.until_ready().await;
        let extensions = self.goto.voice_admin().extensions().await?;
        self.limiter.until_ready().await;
        let numbers = self.goto.voice_admin().phone_numbers().await?;
        self.limiter.until_ready().await;
        let queues = self.goto.voice_admin().call_queues().await?;

        let users = owners
            .into_iter()
            .filter(|owner| !owner.extension.is_empty())
            .map(|owner| StaffLine {
                name: owner
                    .name
                    .filter(|name| !name.is_empty())
                    .unwrap_or_else(|| owner.extension.clone()),
                extension: owner.extension,
            })
            .sorted_by(|a, b| a.name.cmp(&b.name).then(a.extension.cmp(&b.extension)))
            .collect();

        let extension_names: HashMap<String, String> = extensions
            .into_iter()
            .filter_map(|extension| Some((extension.id?, extension.name?)))
            .collect();
        let company_lines = numbers
            .into_iter()
            .filter_map(|phone| {
                let rings = phone
                    .route_id()
                    .and_then(|id| extension_names.get(id))
                    .cloned();
                let number = phone.number?;
                // GoTo names a number by itself when an admin gave it no name.
                let name = phone
                    .name
                    .filter(|name| *name != number && !name.is_empty());
                Some(CompanyLine {
                    number,
                    name,
                    rings,
                })
            })
            .sorted_by(|a, b| a.number.cmp(&b.number))
            .collect();

        let queues = queues
            .into_iter()
            .filter_map(|queue| {
                Some(QueueLine {
                    name: queue.name?,
                    extension: queue.extension_number,
                })
            })
            .sorted_by(|a, b| a.name.cmp(&b.name))
            .collect();

        Ok(PhoneDirectory {
            users,
            company_lines,
            queues,
            notes: vec![
                "The directory is read from GoTo at most once an hour, so a line added since may be missing.".into(),
            ],
        })
    }
}
