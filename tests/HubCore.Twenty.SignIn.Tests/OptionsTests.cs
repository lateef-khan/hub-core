using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Options;

using Xunit;

namespace HubCore.Twenty.SignIn.Tests;

public sealed class OptionsTests
{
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
