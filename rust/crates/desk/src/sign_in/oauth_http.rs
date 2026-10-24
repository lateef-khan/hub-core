use std::future::Future;
use std::pin::Pin;

use oauth2::http;
use oauth2::{AsyncHttpClient, HttpClientError, HttpRequest, HttpResponse};

/// The HTTP client `oauth2` sends its token call with. The crate's own `reqwest` support is
/// built on another version of `reqwest` than the rest of the workspace, so this does the same
/// on the workspace's. It follows no redirect: the token host answers directly.
#[derive(Debug, Clone)]
pub(super) struct OAuthHttp(pub reqwest::Client);

impl<'c> AsyncHttpClient<'c> for OAuthHttp {
    type Error = HttpClientError<reqwest::Error>;
    type Future =
        Pin<Box<dyn Future<Output = Result<HttpResponse, Self::Error>> + Send + Sync + 'c>>;

    fn call(&'c self, request: HttpRequest) -> Self::Future {
        Box::pin(async move {
            let response = self
                .0
                .execute(request.try_into().map_err(Box::new)?)
                .await
                .map_err(Box::new)?;

            let mut builder = http::Response::builder().status(response.status());
            for (name, value) in response.headers() {
                builder = builder.header(name, value);
            }
            builder
                .body(response.bytes().await.map_err(Box::new)?.to_vec())
                .map_err(HttpClientError::Http)
        })
    }
}
