//! Open WebUI keeps a connection's tool filter as one comma-separated string.

use serde::{Deserialize, Deserializer, Serializer};

pub(crate) fn serialize<S: Serializer>(names: &[String], serializer: S) -> Result<S::Ok, S::Error> {
    serializer.serialize_str(&names.join(","))
}

pub(crate) fn deserialize<'de, D: Deserializer<'de>>(
    deserializer: D,
) -> Result<Vec<String>, D::Error> {
    let text = Option::<String>::deserialize(deserializer)?.unwrap_or_default();
    Ok(text
        .split(',')
        .map(str::trim)
        .filter(|name| !name.is_empty())
        .map(str::to_owned)
        .collect())
}

#[cfg(test)]
mod tests {
    use serde::{Deserialize, Serialize};
    use serde_json::json;

    #[derive(Debug, PartialEq, Serialize, Deserialize)]
    struct Holder {
        #[serde(with = "super")]
        names: Vec<String>,
    }

    // `",".join(tools)` in the experiment's setup script, for the public agent's four tools.
    #[test]
    fn names_are_joined_with_commas_and_split_back() {
        let holder = Holder {
            names: ["find_model", "search_parts", "check_unit", "my_unit"]
                .map(String::from)
                .to_vec(),
        };
        let wire = json!({"names": "find_model,search_parts,check_unit,my_unit"});

        assert_eq!(serde_json::to_value(&holder).unwrap(), wire);
        assert_eq!(serde_json::from_value::<Holder>(wire).unwrap(), holder);
    }

    #[test]
    fn an_empty_string_is_no_filter() {
        let holder: Holder = serde_json::from_value(json!({"names": ""})).unwrap();
        assert!(holder.names.is_empty());
    }
}
