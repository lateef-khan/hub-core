use crate::client::Auth;
use crate::models::{CustomAttributeDefinition, CustomAttributeModel};
use crate::{ChatwootClient, Error};

/// The custom attributes the account defines.
#[derive(Debug, Clone, Copy)]
pub struct CustomAttributeDefinitions<'a> {
    client: &'a ChatwootClient,
}

impl<'a> CustomAttributeDefinitions<'a> {
    pub(crate) fn new(client: &'a ChatwootClient) -> Self {
        Self { client }
    }

    /// The attributes defined for contacts, or for conversations.
    pub async fn list(
        &self,
        model: CustomAttributeModel,
    ) -> Result<Vec<CustomAttributeDefinition>, Error> {
        let mut url = self.client.account_url("custom_attribute_definitions");
        url.query_pairs_mut()
            .append_pair("attribute_model", &model.number().to_string());
        self.client.get(url, Auth::User).await
    }
}
