using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Options;

using Xunit;

namespace HubCore.ErpNext.Tests;

public sealed class OptionsTests
{
    [Theory]
    [InlineData("")]
    [InlineData(null)]
    [InlineData("https://erp.public.example.test")]
    public void APublicUrlThatIsEmptyOrAnAddressPassesTheStartupCheck(string? publicUrl)
    {
        var services = new ServiceCollection();
        services.AddErpNextClient(o =>
        {
            o.BaseUrl = "https://erp.example.test";
            o.PublicUrl = publicUrl;
            o.ApiKey = "key";
            o.ApiSecret = "secret";
            o.HubSecret = "hub-secret-of-at-least-32-bytes-long";
        });
        using var provider = services.BuildServiceProvider();

        Assert.Equal("hub-secret-of-at-least-32-bytes-long", provider.GetRequiredService<IOptions<ErpNextOptions>>().Value.HubSecret);
    }

    [Fact]
    public void APublicUrlThatIsNotAnAddressFailsTheStartupCheck()
    {
        var services = new ServiceCollection();
        services.AddErpNextClient(o =>
        {
            o.BaseUrl = "https://erp.example.test";
            o.PublicUrl = "erp";
            o.ApiKey = "key";
            o.ApiSecret = "secret";
            o.HubSecret = "hub-secret-of-at-least-32-bytes-long";
        });
        using var provider = services.BuildServiceProvider();

        Assert.Throws<OptionsValidationException>(() => provider.GetRequiredService<IOptions<ErpNextOptions>>().Value);
    }

    [Fact]
    public void ABaseUrlThatIsNotAnAddressFailsTheStartupCheck()
    {
        var services = new ServiceCollection();
        services.AddErpNextClient(o =>
        {
            o.BaseUrl = "erp";
            o.ApiKey = "key";
            o.ApiSecret = "secret";
            o.HubSecret = "hub-secret-of-at-least-32-bytes-long";
        });
        using var provider = services.BuildServiceProvider();

        Assert.Throws<OptionsValidationException>(() => provider.GetRequiredService<IOptions<ErpNextOptions>>().Value);
    }

    [Fact]
    public void AHubSecretUnder32BytesFailsTheStartupCheckNamingTheLimit()
    {
        var services = new ServiceCollection();
        services.AddErpNextClient(o =>
        {
            o.BaseUrl = "https://erp.example.test";
            o.ApiKey = "key";
            o.ApiSecret = "secret";
            o.HubSecret = new string('a', 31);
        });
        using var provider = services.BuildServiceProvider();

        var failure = Assert.Throws<OptionsValidationException>(() => provider.GetRequiredService<IOptions<ErpNextOptions>>().Value);

        Assert.Contains("at least 32 bytes", failure.Message, StringComparison.Ordinal);
    }

    // 16 two-byte characters are 16 characters long but 32 bytes as UTF-8.
    [Fact]
    public void TheHubSecretLimitCountsUtf8BytesNotCharacters()
    {
        var services = new ServiceCollection();
        services.AddErpNextClient(o =>
        {
            o.BaseUrl = "https://erp.example.test";
            o.ApiKey = "key";
            o.ApiSecret = "secret";
            o.HubSecret = new string('\u00e9', 16);
        });
        using var provider = services.BuildServiceProvider();

        Assert.Equal(16, provider.GetRequiredService<IOptions<ErpNextOptions>>().Value.HubSecret.Length);
    }

    [Fact]
    public void TheBrowserUrlIsThePublicUrlElseTheBaseUrlWithoutATrailingSlash()
    {
        Assert.Equal("https://erp.public.example.test", new ErpNextOptions { BaseUrl = "https://erp.example.test/", PublicUrl = "https://erp.public.example.test/" }.BrowserUrl);
        Assert.Equal("https://erp.example.test", new ErpNextOptions { BaseUrl = "https://erp.example.test/", PublicUrl = "" }.BrowserUrl);
    }
}
