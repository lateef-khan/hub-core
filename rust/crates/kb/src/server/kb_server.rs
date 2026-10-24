use std::sync::Arc;

use rmcp::model::{
    CallToolRequestParams, CallToolResponse, CallToolResult, ContentBlock, ListToolsResult,
    PaginatedRequestParams, ServerCapabilities, ServerConfig, Tool,
};
use rmcp::service::RequestContext;
use rmcp::{ErrorData, RoleServer, ServerHandler};

use super::utils::tool_schema;
use crate::config::{Config, Facet};
use crate::search::{FacetFilter, Searcher, Store};

const TOOL: &str = "search";

/// The MCP handler: it lists the `search` tool and runs it.
#[derive(Debug)]
pub struct KbServer<S> {
    searcher: Arc<Searcher<S>>,
    tool: Tool,
    facets: Vec<String>,
}

// Derived Clone would ask `S: Clone`; the searcher is shared, so it is not needed.
impl<S> Clone for KbServer<S> {
    fn clone(&self) -> Self {
        Self {
            searcher: self.searcher.clone(),
            tool: self.tool.clone(),
            facets: self.facets.clone(),
        }
    }
}

impl<S: Store> KbServer<S> {
    pub fn new(searcher: Arc<Searcher<S>>, config: &Config) -> Self {
        Self {
            searcher,
            tool: Tool::new(TOOL, config.description.clone(), tool_schema(config)),
            facets: config
                .filterable
                .iter()
                .map(|Facet { key, .. }| key.clone())
                .collect(),
        }
    }
}

impl<S: Store> ServerHandler for KbServer<S> {
    fn get_info(&self) -> ServerConfig {
        ServerConfig::new(ServerCapabilities::builder().enable_tools().build())
    }

    async fn list_tools(
        &self,
        _request: Option<PaginatedRequestParams>,
        _context: RequestContext<RoleServer>,
    ) -> Result<ListToolsResult, ErrorData> {
        Ok(ListToolsResult::with_all_items(vec![self.tool.clone()]))
    }

    async fn call_tool(
        &self,
        request: CallToolRequestParams,
        _context: RequestContext<RoleServer>,
    ) -> Result<CallToolResponse, ErrorData> {
        if request.name != TOOL {
            return Err(ErrorData::invalid_params(
                format!("Unknown tool {}.", request.name),
                None,
            ));
        }
        let arguments = request.arguments.unwrap_or_default();
        let text = |key: &str| arguments.get(key).and_then(|value| value.as_str());
        let query = text("query")
            .map(str::trim)
            .filter(|query| !query.is_empty())
            .ok_or_else(|| ErrorData::invalid_params("query is required.", None))?;
        let filters = self
            .facets
            .iter()
            .filter_map(|key| Some(FacetFilter::new(key, text(key)?)))
            .collect();

        let answer = self.searcher.answer(query, filters).await;
        Ok(CallToolResult::success(vec![ContentBlock::text(answer)]).into())
    }
}
