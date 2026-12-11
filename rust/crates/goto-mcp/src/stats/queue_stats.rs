use chrono::Timelike;
use goto::models::ConversationScope;
use itertools::Itertools;

use super::{
    ASK_BUDGET, LONGEST_REPORT_DAYS, QueueStatsCursor, QueueTally, Stats, StatsError, SummaryCall,
    wanted,
};
use crate::tools::{Direction, QueueGroupBy, QueueStatsAnswer, QueueStatsAsk, QueueStatsRow};
use crate::utils::local_days::day_range;

impl Stats {
    /// Counts the inbound calls of the range in the order they started, for at most
    /// [`ASK_BUDGET`]; a cursor goes on after the last call an earlier part counted.
    pub async fn queue_stats(&self, ask: QueueStatsAsk) -> Result<QueueStatsAnswer, StatsError> {
        let deadline = (self.clock)() + ASK_BUDGET;
        let (start, end) = day_range(&ask.from, &ask.to, self.zone).map_err(StatsError::Ask)?;
        self.check_range(start, end, LONGEST_REPORT_DAYS)?;
        let queue = wanted(ask.queue.as_deref());
        let place = QueueStatsCursor {
            start,
            end,
            group_by: ask.group_by,
            queue: queue.map(str::to_owned),
            after: None,
        };
        let after = match wanted(ask.cursor.as_deref()) {
            Some(text) => QueueStatsCursor::read(text, &place)?.after,
            None => None,
        };

        let list = self
            .read_calls(start, end, Some(ConversationScope::External))
            .await?;
        let inbound: Vec<&SummaryCall> = list
            .calls
            .iter()
            .filter(|call| call.direction == Direction::Inbound)
            .sorted_by(|a, b| a.created.cmp(&b.created).then(a.id.cmp(&b.id)))
            .collect();
        let counted_before = after.as_ref().map_or(0, |(created, id)| {
            inbound.partition_point(|call| (call.created, &call.id) <= (*created, id))
        });

        let mut notes = self.list_notes(&list, end);
        let rest = &inbound[counted_before..];
        let (visits, covered) = self.queue_visits(rest, deadline, None, &mut notes).await?;
        let counted = &rest[..covered];

        let rows = counted
            .iter()
            .flat_map(|call| {
                let local = call.created.with_timezone(&self.zone);
                let period = match ask.group_by {
                    QueueGroupBy::Queue => None,
                    QueueGroupBy::QueueDay => Some((0, local.format("%Y-%m-%d").to_string())),
                    QueueGroupBy::QueueHour => {
                        Some((local.hour(), format!("{:02}:00", local.hour())))
                    }
                };
                visits
                    .get(&call.id)
                    .into_iter()
                    .flatten()
                    .map(move |visit| ((visit.name().to_owned(), period.clone()), visit))
            })
            .filter(|(_, visit)| {
                queue.is_none_or(|wanted| {
                    visit.name().eq_ignore_ascii_case(wanted)
                        || visit.queue_id.as_deref() == Some(wanted)
                })
            })
            .into_group_map()
            .into_iter()
            .sorted_by(|(a, _), (b, _)| a.cmp(b))
            .map(|((queue, period), visits)| QueueStatsRow {
                queue,
                period: period.map(|(_, name)| name),
                counts: visits.into_iter().collect::<QueueTally>().counts(),
            })
            .collect();

        let next_cursor = counted.last().filter(|_| covered < rest.len()).map(|call| {
            QueueStatsCursor {
                after: Some((call.created, call.id.clone())),
                ..place
            }
            .text()
        });
        if let Some(cursor) = &next_cursor {
            notes.insert(
                0,
                format!(
                    "Partial: {} of {} calls counted. Call queue_stats again with cursor={cursor} to continue.",
                    counted_before + covered,
                    inbound.len()
                ),
            );
        }
        if counted_before > 0 {
            notes.push("These rows count only the calls after the last part. Add them to the rows of the earlier parts.".into());
        }
        notes.push("A call that went through two queues counts in each. Only inbound calls from outside the company are read.".into());
        Ok(QueueStatsAnswer {
            time_zone: self.zone.name().into(),
            rows,
            complete: next_cursor.is_none(),
            next_cursor,
            notes,
        })
    }
}
