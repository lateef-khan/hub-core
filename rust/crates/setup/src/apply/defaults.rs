//! How Hub Core's programs use Open WebUI, which is how every company wants it: files are read
//! whole and searched with grep tools (no embedding, no vector database), long chats are
//! summarized, and the extras that cost model calls or put text in a prompt nobody asked for are
//! off.
//!
//! Open WebUI v0.13.0 reads each of these from its database after its first start, so an
//! environment variable cannot change them on a database that exists. Each is read first and
//! written only when it differs, so a run that has nothing to change writes nothing.
//!
//! Not set here, because they belong to the company: the embedding engine and model, web search,
//! the document readers, the agent models.

use open_webui::models::RetrievalConfig;

use super::{Apply, Report};

const TEXT_SPLITTER: &str = "token";
const CHUNK_SIZE: u64 = 2000;
const CHUNK_OVERLAP: u64 = 200;
const TOP_K: u64 = 15;

pub(super) async fn apply(apply: &Apply<'_>, report: &mut Report) {
    if let Err(error) = memory_system_context(apply).await {
        report.failed("Open WebUI setting: memories in the system prompt", error);
    }
    if let Err(error) = retrieval(apply).await {
        report.failed("Open WebUI setting: file reading and splitting", error);
    }
    if let Err(error) = context_compaction(apply).await {
        report.failed("Open WebUI setting: context compaction", error);
    }
    if let Err(error) = tasks(apply).await {
        report.failed(
            "Open WebUI setting: autocomplete, tags, retrieval query, follow-ups and the task model",
            error,
        );
    }
}

/// A user's saved memories are not put into the system prompt of an agent.
async fn memory_system_context(apply: &Apply<'_>) -> Result<(), open_webui::Error> {
    let settings = apply.client.admin_settings();
    let mut config = settings.admin_config().await?;
    if !config.enable_memory_system_context {
        return Ok(());
    }
    config.enable_memory_system_context = false;
    settings.set_admin_config(&config).await?;
    tracing::info!("memories are no longer put in the system prompt");
    Ok(())
}

/// Files are kept as text and read whole; the splitter, chunks and top K are for the places that
/// still split text.
async fn retrieval(apply: &Apply<'_>) -> Result<(), open_webui::Error> {
    let settings = apply.client.admin_settings();
    let wanted = RetrievalConfig {
        text_splitter: Some(TEXT_SPLITTER.to_owned()),
        chunk_size: Some(CHUNK_SIZE),
        chunk_overlap: Some(CHUNK_OVERLAP),
        top_k: Some(TOP_K),
        bypass_embedding_and_retrieval: Some(true),
    };
    if settings.retrieval_config().await? == wanted {
        return Ok(());
    }
    settings.update_retrieval_config(&wanted).await?;
    tracing::info!("file reading is set: grep only, no embedding");
    Ok(())
}

async fn context_compaction(apply: &Apply<'_>) -> Result<(), open_webui::Error> {
    let settings = apply.client.admin_settings();
    let mut config = settings.chats_config().await?;
    if config.enable_context_compaction {
        return Ok(());
    }
    config.enable_context_compaction = true;
    settings.set_chats_config(&config).await?;
    tracing::info!("context compaction is on");
    Ok(())
}

/// Autocomplete, tags, the retrieval query and follow-ups are off (each costs model calls), and the task model
/// is the one the company names, if it names one.
async fn tasks(apply: &Apply<'_>) -> Result<(), open_webui::Error> {
    let settings = apply.client.admin_settings();
    let mut config = settings.tasks_config().await?;
    let mut changed = false;
    for enabled in [
        &mut config.enable_autocomplete_generation,
        &mut config.enable_tags_generation,
        &mut config.enable_retrieval_query_generation,
        &mut config.enable_follow_up_generation,
    ] {
        if *enabled {
            *enabled = false;
            changed = true;
        }
    }

    if let Some(model) = &apply.file.task_model {
        for slot in [&mut config.task_model, &mut config.task_model_external] {
            if slot.as_deref() != Some(model.as_str()) {
                *slot = Some(model.clone());
                changed = true;
            }
        }
    }
    if changed {
        settings.set_tasks_config(&config).await?;
        tracing::info!(
            "autocomplete, tags, retrieval query and follow-up generation are off and the task model is set"
        );
    }
    Ok(())
}
