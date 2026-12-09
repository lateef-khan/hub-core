mod run_note;

use std::fmt;

use jsonwebtoken::{Algorithm, EncodingKey, Header};
use secrecy::{ExposeSecret, SecretString};

use crate::Error;
pub(crate) use run_note::RunNote;

/// The program's own Ed25519 private key, which signs a short run note for each call to Agno.
/// Agno checks the note with the matching public key in its `JWT_VERIFICATION_KEY` list. The key
/// is never logged: its `Debug` shows nothing of it.
#[derive(Clone)]
pub struct RunKey {
    key: EncodingKey,
}

impl RunKey {
    /// The key from its PKCS#8 PEM text, as `openssl genpkey -algorithm ed25519` writes it.
    ///
    /// # Errors
    ///
    /// [`Error::InvalidKey`] when the text is not such a key; a note is signed once to prove it.
    pub fn from_pem(pem: &SecretString) -> Result<Self, Error> {
        let key = EncodingKey::from_ed_pem(pem.expose_secret().as_bytes())
            .map_err(|error| Error::InvalidKey(error.to_string()))?;
        let key = Self { key };
        key.sign(&RunNote::probe())?;
        Ok(key)
    }

    pub(crate) fn sign(&self, note: &RunNote<'_>) -> Result<String, Error> {
        jsonwebtoken::encode(&Header::new(Algorithm::EdDSA), note, &self.key)
            .map_err(|error| Error::InvalidKey(error.to_string()))
    }
}

impl fmt::Debug for RunKey {
    fn fmt(&self, formatter: &mut fmt::Formatter<'_>) -> fmt::Result {
        formatter.write_str("RunKey(..)")
    }
}
