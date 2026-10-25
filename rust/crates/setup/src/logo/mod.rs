//! The brand logo, as the picture of every agent. Open WebUI takes a model's picture as a
//! `data:image/<png|jpeg|gif|webp>;base64,...` URI, rejects an SVG one (it can hold a script),
//! and silently turns an invalid one into no picture, so the type is checked here, before
//! anything is sent.

mod logo_error;
mod utils;

use std::path::Path;

use base64::Engine;
use base64::engine::general_purpose::STANDARD;

pub use logo_error::LogoError;

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Logo {
    data_uri: String,
}

impl Logo {
    pub fn load(path: &Path) -> Result<Self, LogoError> {
        let bytes = std::fs::read(path).map_err(|source| LogoError::Read {
            path: path.to_owned(),
            source,
        })?;
        let kind = utils::image_type::of(&bytes).map_err(|error| LogoError::Unsupported {
            path: path.to_owned(),
            reason: error,
        })?;
        Ok(Self {
            data_uri: format!("data:image/{kind};base64,{}", STANDARD.encode(&bytes)),
        })
    }

    pub fn data_uri(&self) -> &str {
        &self.data_uri
    }
}

#[cfg(test)]
mod tests;
