use rmcp::model::JsonObject;
use serde_json::json;

use crate::config::{Config, Facet};

/// The JSON schema of the `search` tool's arguments: the question, and one optional text per
/// facet the config lists.
pub(crate) fn tool_schema(config: &Config) -> JsonObject {
    let mut properties = serde_json::Map::new();
    properties.insert(
        "query".into(),
        json!({
            "type": "string",
            "description": "What to look up, as a question or a few words.",
        }),
    );
    for facet in &config.filterable {
        properties.insert(
            facet.key.clone(),
            json!({ "type": "string", "description": facet_description(facet) }),
        );
    }
    let schema = json!({
        "type": "object",
        "properties": properties,
        "required": ["query"],
    });
    match schema {
        serde_json::Value::Object(object) => object,
        _ => unreachable!("the schema is an object literal"),
    }
}

fn facet_description(facet: &Facet) -> String {
    let mut text = format!(
        "{} Matched exactly, so leave it out when the question does not name it: a filter that \
         matches nothing returns nothing.",
        facet.description.trim()
    );
    if let Some(resolve) = &facet.resolve {
        text.push_str(&format!(
            " To find the value, search once for \"{}\" with {} set to {}, and read {}. Copy it \
             exactly; never build one.",
            resolve.query, resolve.via.key, resolve.via.value, resolve.read
        ));
    }
    text
}

#[cfg(test)]
mod tests {
    use serde_json::json;

    use super::tool_schema;
    use crate::config::Config;

    #[test]
    fn each_facet_in_the_config_is_an_optional_text_argument() {
        let config: Config = serde_norway::from_str(
            "
qdrant: { url: 'http://qdrant:6334', collection: cards, vector: dense }
embeddings: { model: text-embedding-3-small, dimensions: 1024 }
fields: { body: body }
filterable:
  - key: model
    description: One machine and its year, such as x80-2021.
    resolve:
      via: { key: lookup, value: model-numbers }
      query: '<product> model number'
      read: the Tag column of the row for the person's year
  - { key: lookup, description: The only value is model-numbers. }
",
        )
        .unwrap();

        let schema = tool_schema(&config);

        assert_eq!(schema["required"], json!(["query"]));
        assert_eq!(schema["properties"]["query"]["type"], "string");
        assert_eq!(schema["properties"]["lookup"]["type"], "string");
        let model = schema["properties"]["model"]["description"]
            .as_str()
            .unwrap();
        assert!(model.starts_with("One machine and its year, such as x80-2021."));
        assert!(model.contains(
            "search once for \"<product> model number\" with lookup set to model-numbers"
        ));
    }
}
