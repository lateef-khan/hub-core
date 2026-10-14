using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Options;

using Xunit;

namespace HubCore.Twenty.SignIn.Tests;

public sealed class OptionsTests
{
    [Theory]
    [InlineData("")]
    [InlineData(null)]
    [InlineData("https://crm.public.example.test")]
    public void APublicUrlThatIsEmptyOrAnAddressPassesTheStartupCheck(string? publicUrl)
    {
        var services = new ServiceCollection();
        services.AddTwentyHubClient(o =>
        {
            o.BaseUrl = "https://crm.example.test";
            o.PublicUrl = publicUrl;
            o.HubSecret = "hub-secret";
        });
        using var provider = services.BuildServiceProvider();

        Assert.Equal("hub-secret", provider.GetRequiredService<IOptions<TwentyHubOptions>>().Value.HubSecret);
    }

    [Fact]
    public void APublicUrlThatIsNotAnAddressFailsTheStartupCheck()
    {
        var services = new ServiceCollection();
        services.AddTwentyHubClient(o =>
        {
            o.BaseUrl = "https://crm.example.test";
            o.PublicUrl = "crm";
            o.HubSecret = "hub-secret";
        });
        using var provider = services.BuildServiceProvider();

        Assert.Throws<OptionsValidationException>(() => provider.GetRequiredService<IOptions<TwentyHubOptions>>().Value);
    }

    [Fact]
    public void ABaseUrlThatIsNotAnAddressFailsTheStartupCheck()
    {
        var services = new ServiceCollection();
        services.AddTwentyHubClient(o =>
        {
            o.BaseUrl = "crm";
            o.HubSecret = "hub-secret";
        });
        using var provider = services.BuildServiceProvider();

        Assert.Throws<OptionsValidationException>(() => provider.GetRequiredService<IOptions<TwentyHubOptions>>().Value);
    }
}
