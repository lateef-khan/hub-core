use serde::Serialize;

/// A website (live chat widget) inbox to create.
#[derive(Debug, Clone, Default, PartialEq, Eq)]
pub struct NewWebsiteInbox {
    pub name: String,
    pub website_url: String,
    pub welcome_title: Option<String>,
    pub welcome_tagline: Option<String>,
    pub widget_color: Option<String>,
}

#[derive(Serialize)]
struct Channel<'a> {
    #[serde(rename = "type")]
    kind: &'static str,
    website_url: &'a str,
    #[serde(skip_serializing_if = "Option::is_none")]
    welcome_title: Option<&'a str>,
    #[serde(skip_serializing_if = "Option::is_none")]
    welcome_tagline: Option<&'a str>,
    #[serde(skip_serializing_if = "Option::is_none")]
    widget_color: Option<&'a str>,
}

/// Chatwoot wants the widget settings nested under `channel`.
impl Serialize for NewWebsiteInbox {
    fn serialize<S: serde::Serializer>(&self, serializer: S) -> Result<S::Ok, S::Error> {
        use serde::ser::SerializeStruct;

        let mut body = serializer.serialize_struct("NewWebsiteInbox", 2)?;
        body.serialize_field("name", &self.name)?;
        body.serialize_field(
            "channel",
            &Channel {
                kind: "web_widget",
                website_url: &self.website_url,
                welcome_title: self.welcome_title.as_deref(),
                welcome_tagline: self.welcome_tagline.as_deref(),
                widget_color: self.widget_color.as_deref(),
            },
        )?;
        body.end()
    }
}
