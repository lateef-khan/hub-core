use std::collections::BTreeMap;

use rmcp::model::JsonObject;
use serde::Serialize;

use crate::config::{Config, Facet};

#[derive(Serialize)]
struct Schema {
    #[serde(rename = "type")]
    kind: &'static str,
    properties: BTreeMap<String, Property>,
    required: [&'static str; 1],
}

#[derive(Serialize)]
struct Property {
    #[serde(rename = "type")]
    kind: &'static str,
    description: String,
}

impl Property {
    fn text(description: impl Into<String>) -> Self {
        Self {
            kind: "string",
            description: description.into(),
        }
    }
}

/// The JSON schema of the `search` tool's arguments: the question, and one optional text per
/// facet the config lists. MCP takes the schema as a JSON object, so it is built as a struct and
/// handed over in that form.
pub(crate) fn tool_schema(config: &Config) -> JsonObject {
    let mut properties = BTreeMap::new();
    properties.insert(
        "query".to_owned(),
        Property::text("What to look up, as a question or a few words."),
    );
    for facet in &config.filterable {
        properties.insert(facet.key.clone(), Property::text(facet_description(facet)));
    }
    let schema = Schema {
        kind: "object",
        properties,
        required: ["query"],
    };
    serde_json::from_value(serde_json::to_value(schema).expect("the schema serializes"))
        .expect("the schema is an object")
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
store: { kind: qdrant, url: 'http://qdrant:6334', collection: cards, vector: dense }
provider: { kind: openai, model: text-embedding-3-small, dimensions: 1024 }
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
