using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Options;

using Xunit;

namespace HubCore.Frappe.Tests;

public sealed class OptionsTests
{
    [Fact]
    public void ABaseUrlThatIsNotAnAddressFailsTheStartupCheck()
    {
        var services = new ServiceCollection();
        services.AddFrappeClient(o =>
        {
            o.BaseUrl = "erp";
            o.ApiKey = "key";
            o.ApiSecret = "secret";
        });
        using var provider = services.BuildServiceProvider();

        Assert.Throws<OptionsValidationException>(() => provider.GetRequiredService<IOptions<FrappeOptions>>().Value);
    }
}
