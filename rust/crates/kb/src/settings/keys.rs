use hub_settings::SettingsError;
use secrecy::SecretString;
use serde::Deserialize;

/// The two keys the search needs. They are shared names, so each is read on its own prefix.
#[derive(Clone)]
pub struct Keys {
    pub qdrant: SecretString,
    pub openai: SecretString,
}

impl std::fmt::Debug for Keys {
    fn fmt(&self, formatter: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        formatter.write_str("Keys(..)")
    }
}

#[derive(Deserialize)]
struct Key {
    api_key: SecretString,
}

impl Keys {
    pub fn load() -> Result<Self, SettingsError> {
        Ok(Self {
            qdrant: hub_settings::load::<Key>("QDRANT_")?.api_key,
            openai: hub_settings::load::<Key>("OPENAI_")?.api_key,
        })
    }
}
