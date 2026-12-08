use std::sync::Arc;

use rmcp::handler::server::router::tool::ToolRouter;
use rmcp::handler::server::wrapper::{Json, Parameters};
use rmcp::{ErrorData, ServerHandler, tool, tool_handler, tool_router};

use crate::stats::{Stats, StatsError};
use crate::tools::{
    CallStatsAnswer, CallStatsAsk, ListCallsAnswer, ListCallsAsk, PhoneDirectory, QueueStatsAnswer,
    QueueStatsAsk,
};

/// The MCP handler. Every tool only reads: it calls GoTo's reports, users and voice admin
/// lists, and never a GoTo call that changes anything.
#[derive(Debug, Clone)]
pub struct CallStatsServer {
    stats: Arc<Stats>,
    tool_router: ToolRouter<Self>,
}

#[tool_router]
impl CallStatsServer {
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
        description = "Counts the calls of each GoTo call queue over whole days: offered, answered, abandoned (the caller hung up while waiting) and other_left, with the answer rate and the wait. Optionally per day or per hour. Exact counts from each call's detailed report. A long range not read before can take a minute. Read notes and tell the person what they say.",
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
    instructions = "Counts and lists the company's GoTo Connect phone calls for reports. Start with phone_directory to learn the names of staff lines, company lines and queues."
)]
impl ServerHandler for CallStatsServer {}

/// An ask that cannot be answered says what to change. GoTo's error goes to the log; it never
/// holds a tool's answer or an outside number, because no tool sends one to GoTo.
fn to_error(error: StatsError) -> ErrorData {
    match error {
        StatsError::Ask(text) => ErrorData::invalid_params(text, None),
        StatsError::GoTo(error) => {
            tracing::warn!(%error, "GoTo did not answer a call stats tool");
            ErrorData::internal_error(format!("GoTo did not answer: {error}"), None)
        }
    }
}
