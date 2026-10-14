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
            o.HubSecret = "hub-secret";
        });
        using var provider = services.BuildServiceProvider();

        Assert.Equal("hub-secret", provider.GetRequiredService<IOptions<ErpNextOptions>>().Value.HubSecret);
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
            o.HubSecret = "hub-secret";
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
            o.HubSecret = "hub-secret";
        });
        using var provider = services.BuildServiceProvider();

        Assert.Throws<OptionsValidationException>(() => provider.GetRequiredService<IOptions<ErpNextOptions>>().Value);
    }
}
