use std::collections::BTreeMap;
use std::time::Duration;

use goto::GoToClient;

use crate::timed_cache::TimedCache;

const DIAL_PLAN_ENDING: &str = " Start";

/// The brand behind each company number: the dial plan it rings, without `Start`. The whole
/// account is read at once and kept for an hour.
#[derive(Debug)]
pub struct CompanyLines {
    goto: GoToClient,
    lines: TimedCache<BTreeMap<String, String>>,
}

impl CompanyLines {
    pub fn new(goto: GoToClient) -> Self {
        Self {
            goto,
            lines: TimedCache::new(Duration::from_secs(3600)),
        }
    }

    /// The brand of a company number in E.164, or `None` for a number GoTo does not route to a
    /// dial plan.
    pub async fn find_brand(&self, company_line: &str) -> Result<Option<String>, goto::Error> {
        let lines = self
            .lines
            .get_or_load(|| async {
                let plans = self.goto.voice_admin().company_lines().await?;
                Ok::<_, goto::Error>(
                    plans
                        .into_iter()
                        .map(|(number, plan)| {
                            let brand = plan.strip_suffix(DIAL_PLAN_ENDING).unwrap_or(&plan);
                            (number, brand.to_owned())
                        })
                        .collect(),
                )
            })
            .await?;
        Ok(lines.get(company_line).cloned())
    }
}
