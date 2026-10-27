use open_webui::models::{ApiType, ModelInfo, OpenAiConnection};

/// The API type of the connection that serves the provider model `base`, or why it is not
/// known. Only a model of an AI connection (`owned_by: openai`) has a connection in that list;
/// a model of another kind takes the chat completions form, as before.
pub(crate) fn api_type_of(
    base: &str,
    models: &[ModelInfo],
    connections: &[OpenAiConnection],
) -> Result<ApiType, String> {
    let model = models
        .iter()
        .find(|model| model.id == base)
        .ok_or_else(|| format!("Open WebUI lists no model {base}"))?;
    if model.owned_by.as_deref() != Some("openai") {
        return Ok(ApiType::ChatCompletions);
    }
    let index = model
        .url_idx
        .ok_or_else(|| format!("Open WebUI names no connection for the model {base}"))?;
    connections
        .iter()
        .find(|connection| connection.index == index)
        .map(|connection| connection.api_type)
        .ok_or_else(|| format!("Open WebUI has no connection number {index} for the model {base}"))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn model(id: &str, owned_by: &str, url_idx: Option<usize>) -> ModelInfo {
        ModelInfo {
            id: id.into(),
            name: None,
            owned_by: Some(owned_by.into()),
            url_idx,
        }
    }

    fn connection(index: usize, api_type: ApiType) -> OpenAiConnection {
        OpenAiConnection {
            index,
            url: format!("https://provider-{index}.example.test/v1"),
            api_type,
        }
    }

    #[test]
    fn the_form_follows_the_connection_of_the_model_not_the_model_name() {
        let models = [
            model("gpt-6-luna", "openai", Some(0)),
            model("muse-spark-1.3-contributor", "openai", Some(1)),
            model("local-chat", "openai", Some(2)),
        ];
        let connections = [
            connection(0, ApiType::Responses),
            connection(1, ApiType::Responses),
            connection(2, ApiType::ChatCompletions),
        ];

        let of = |id| api_type_of(id, &models, &connections);

        assert_eq!(of("gpt-6-luna"), Ok(ApiType::Responses));
        assert_eq!(of("muse-spark-1.3-contributor"), Ok(ApiType::Responses));
        assert_eq!(of("local-chat"), Ok(ApiType::ChatCompletions));
    }

    #[test]
    fn a_model_of_another_kind_takes_the_chat_completions_form() {
        let models = [model("llama3", "ollama", Some(0))];
        let connections = [connection(0, ApiType::Responses)];

        assert_eq!(
            api_type_of("llama3", &models, &connections),
            Ok(ApiType::ChatCompletions)
        );
    }

    #[test]
    fn a_model_or_connection_that_cannot_be_found_is_an_error_that_names_it() {
        let models = [
            model("gpt-6-luna", "openai", Some(3)),
            model("lost", "openai", None),
        ];
        let connections = [connection(0, ApiType::Responses)];

        assert!(
            api_type_of("missing", &models, &connections)
                .unwrap_err()
                .contains("missing")
        );
        assert!(
            api_type_of("lost", &models, &connections)
                .unwrap_err()
                .contains("lost")
        );
        assert!(
            api_type_of("gpt-6-luna", &models, &connections)
                .unwrap_err()
                .contains("number 3")
        );
    }
}
