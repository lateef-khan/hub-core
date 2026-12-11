use std::sync::Arc;

use rmcp::handler::server::router::tool::ToolRouter;
use rmcp::handler::server::wrapper::{Json, Parameters};
use rmcp::{ErrorData, ServerHandler, tool, tool_handler, tool_router};

use crate::stats::{Stats, StatsError};
use crate::tools::{
    AgentStatsAnswer, AgentStatsAsk, CallStatsAnswer, CallStatsAsk, ListCallsAnswer, ListCallsAsk,
    PhoneDirectory, QueueCallersAnswer, QueueCallersAsk, QueueStatsAnswer, QueueStatsAsk,
};

/// The MCP handler. Every tool only reads: it calls GoTo's reports, users and voice admin
/// lists, and never a GoTo call that changes anything. The Contact Center reports are read with
/// a POST that changes nothing.
#[derive(Debug, Clone)]
pub struct GoToMcpServer {
    stats: Arc<Stats>,
    tool_router: ToolRouter<Self>,
}

#[tool_router]
impl GoToMcpServer {
    pub fn new(stats: Arc<Stats>) -> Self {
        Self {
            stats,
            tool_router: Self::tool_router(),
        }
    }

    #[tool(
        description = "Counts the company's GoTo phone calls over whole days, as totals or split into rows (by day, week, month, weekday, hour, staff line, company line or direction). Exact counts, done in code. An inbound call is answered when a staff line took part in it; missed, voicemail and abandoned_in_queue are inbound calls no staff line took, by GoTo's outcome for the caller; other_unanswered is the rest. Outbound calls have no answered or missed count. Read notes and tell the person what they say.",
        annotations(
            read_only_hint = true,
            destructive_hint = false,
            idempotent_hint = true,
            open_world_hint = false
        )
    )]
    async fn call_stats(
        &self,
        Parameters(ask): Parameters<CallStatsAsk>,
    ) -> Result<Json<CallStatsAnswer>, ErrorData> {
        self.stats.call_stats(ask).await.map(Json).map_err(to_error)
    }

    #[tool(
        description = "Counts the calls of each GoTo call queue over whole days from each call's detailed report: offered, answered, abandoned (the caller hung up while waiting) and other_left, with the answer rate and the wait. Optionally per day or per hour. One call answers within about a minute. If complete is false, call again with next_cursor (and the same from, to, group_by and queue) and add the parts together: add the counts, take answer_rate as answered / offered of the sums and the largest wait_seconds_max. Ask once with no queue filter rather than once per queue: parallel calls share one GoTo budget and each gets slower. For GoTo's own Queue caller board (callers, handled, abandoned, outflowed), queue_callers is faster. Read notes and tell the person what they say.",
        annotations(
            read_only_hint = true,
            destructive_hint = false,
            idempotent_hint = true,
            open_world_hint = false
        )
    )]
    async fn queue_stats(
        &self,
        Parameters(ask): Parameters<QueueStatsAsk>,
    ) -> Result<Json<QueueStatsAnswer>, ErrorData> {
        self.stats
            .queue_stats(ask)
            .await
            .map(Json)
            .map_err(to_error)
    }

    #[tool(
        description = "Lists single GoTo calls, newest first, so a person can check a number from call_stats or queue_stats. At most 7 days per ask and 200 calls per answer; next_cursor gives the next calls. The party outside shows only its last 4 digits, and never a name.",
        annotations(
            read_only_hint = true,
            destructive_hint = false,
            idempotent_hint = true,
            open_world_hint = false
        )
    )]
    async fn list_calls(
        &self,
        Parameters(ask): Parameters<ListCallsAsk>,
    ) -> Result<Json<ListCallsAnswer>, ErrorData> {
        self.stats.list_calls(ask).await.map(Json).map_err(to_error)
    }

    #[tool(
        description = "The numbers of GoTo's Queue caller board, from its Contact Center Analytics, over whole days: per queue, per day or per hour, the callers, handled, abandoned and outflowed, the waits, the speed of answer and the service level. list_callers also lists each caller, newest first, with only the last 4 digits of their number. At most 92 days. Faster than queue_stats; ask once with no queue filter rather than once per queue, since GoTo allows only about 10 of these reads a minute. Read notes and tell the person what they say.",
        annotations(
            read_only_hint = true,
            destructive_hint = false,
            idempotent_hint = true,
            open_world_hint = false
        )
    )]
    async fn queue_callers(
        &self,
        Parameters(ask): Parameters<QueueCallersAsk>,
    ) -> Result<Json<QueueCallersAnswer>, ErrorData> {
        self.stats
            .queue_callers(ask)
            .await
            .map(Json)
            .map_err(to_error)
    }

    #[tool(
        description = "The numbers of GoTo's Agent performance board, from its Contact Center Analytics, per agent over whole days: logged in, available, working and paused time, utilization and occupancy, handled calls, talk, wrap-up and handle time, missed rings, and the time per pause reason. At most 14 days; a range not read before can take a minute. Read notes and tell the person what they say.",
        annotations(
            read_only_hint = true,
            destructive_hint = false,
            idempotent_hint = true,
            open_world_hint = false
        )
    )]
    async fn agent_stats(
        &self,
        Parameters(ask): Parameters<AgentStatsAsk>,
    ) -> Result<Json<AgentStatsAnswer>, ErrorData> {
        self.stats
            .agent_stats(ask)
            .await
            .map(Json)
            .map_err(to_error)
    }

    #[tool(
        description = "Lists the names the other tools take: staff lines with their extensions, company numbers with their names and what they ring, and call queues.",
        annotations(
            read_only_hint = true,
            destructive_hint = false,
            idempotent_hint = true,
            open_world_hint = false
        )
    )]
    async fn phone_directory(&self) -> Result<Json<PhoneDirectory>, ErrorData> {
        self.stats
            .phone_directory()
            .await
            .map(Json)
            .map_err(to_error)
    }
}

#[tool_handler(
    router = self.tool_router,
    instructions = "Counts and lists the company's GoTo Connect phone calls for reports. Start with phone_directory to learn the names of staff lines, company lines and queues. queue_callers and agent_stats give the numbers of GoTo's Contact Center boards."
)]
impl ServerHandler for GoToMcpServer {}

/// An ask that cannot be answered says what to change. GoTo's error goes only to the log.
fn to_error(error: StatsError) -> ErrorData {
    match error {
        StatsError::Ask(text) => ErrorData::invalid_params(text, None),
        StatsError::Refused(text) => ErrorData::internal_error(text, None),
        StatsError::GoTo(error) => {
            tracing::warn!(%error, "GoTo did not answer a GoTo MCP tool");
            ErrorData::internal_error("GoTo did not answer. Try again later.", None)
        }
    }
}
