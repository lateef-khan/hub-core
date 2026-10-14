using HubCore.Calls;
using HubCore.TestKit;
using HubCore.TestKit.Fakes;

using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Logging;
using Microsoft.Extensions.Options;

using Xunit;

namespace HubCore.Tests.Calls;

public sealed class PhoneDepartmentCheckTests
{
    private static CancellationToken Cancel => TestContext.Current.CancellationToken;

    [Fact]
    public async Task ADepartmentWhoseExtensionThePhoneSystemDoesNotHaveIsReported()
    {
        var logger = new CapturingLogger<PhoneDepartmentCheck>();

        var missing = await Check(new FakePhoneSystem(extensions: new HashSet<string> { "1001" }), logger, new() { ["sales"] = "1001", ["service"] = "1101" })
            .CheckOnceAsync(Cancel);

        Assert.Equal(new Dictionary<string, string> { ["service"] = "1101" }, missing);
        Assert.Contains(logger.Entries, e => e.Level == LogLevel.Warning && e.Message.Contains("service", StringComparison.Ordinal));
    }

    [Fact]
    public async Task ADepartmentThatIsNoExtensionIsReportedWithoutAPhoneSystem()
    {
        var logger = new CapturingLogger<PhoneDepartmentCheck>();

        var missing = await Check(new FakePhoneSystem(extensions: null), logger, new() { ["sales"] = "11 01" }).CheckOnceAsync(Cancel);

        Assert.Empty(missing);
        Assert.Contains(logger.Entries, e => e.Level == LogLevel.Warning && e.Message.Contains("not an extension the phone system can dial", StringComparison.Ordinal));
    }

    private static PhoneDepartmentCheck Check(FakePhoneSystem phone, CapturingLogger<PhoneDepartmentCheck> logger, Dictionary<string, string> departments)
    {
        var transfer = new PhoneTransferOptions();
        foreach (var (department, extension) in departments)
        {
            transfer.Departments[department] = extension;
        }

        var services = new ServiceCollection().AddSingleton<IPhoneSystem>(phone).BuildServiceProvider();

        return new(services.GetRequiredService<IServiceScopeFactory>(), Options.Create(transfer), logger);
    }
}
