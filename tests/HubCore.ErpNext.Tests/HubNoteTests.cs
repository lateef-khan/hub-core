using System.Buffers.Text;

using Xunit;

namespace HubCore.ErpNext.Tests;

public sealed class HubNoteTests
{
    [Fact]
    public void SigningTheRfc7515ExampleGivesTheRfcSignature()
    {
        // RFC 7515, appendix A.1: the exact header and payload octets and the JWK "k" value.
        const string header = "{\"typ\":\"JWT\",\r\n \"alg\":\"HS256\"}";
        const string payload = "{\"iss\":\"joe\",\r\n \"exp\":1300819380,\r\n \"http://example.com/is_root\":true}";
        var key = Base64Url.DecodeFromChars(
            "AyM1SysPpbyDfgZld3umj1qzKObwVMkoqQ-EstJQLr_T-1qS0gZH75aKtMN3Yj0iPS4hcgUuTwjAzZr1Z9CAow");

        var token = HubNote.Sign(header, payload, key);

        Assert.Equal(
            "eyJ0eXAiOiJKV1QiLA0KICJhbGciOiJIUzI1NiJ9" +
            ".eyJpc3MiOiJqb2UiLA0KICJleHAiOjEzMDA4MTkzODAsDQogImh0dHA6Ly9leGFtcGxlLmNvbS9pc19yb290Ijp0cnVlfQ" +
            ".dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk",
            token);
    }
}
