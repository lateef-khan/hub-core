using HubCore.Handoffs.Callback;
using HubCore.Tests.Desk;
using HubCore.TestKit;
using HubCore.TestKit.Fakes;

using Microsoft.Extensions.Caching.Hybrid;
using Microsoft.Extensions.DependencyInjection;

namespace HubCore.Tests.Handoffs.Callback;

/// <summary>
/// The handoffs and the phone added together over a replaying Desk. Dana owns line <see cref="DanasLine"/> in the Phone
/// System, is a Person with the email <c>Dana@Example.test</c>, and is Desk user 3 once <see cref="LinkDana"/> runs.
/// </summary>
internal sealed class CallbackTestHost : IAsyncDisposable
{
    public const string DanasLine = "d3d10a08-2269-4872-a904-261c68494270";

    public const string DanasEmail = "dana@example.test";

    private readonly TestDeskHost _host;

    private CallbackTestHost(TestDeskHost host, FakePhoneSystem phone, FakePersonDirectory people, InMemoryLinkedUserStore links)
    {
        _host = host;
        Phone = phone;
        People = people;
        Links = links;
    }

    public FakePhoneSystem Phone { get; }

    public FakePersonDirectory People { get; }

    public InMemoryLinkedUserStore Links { get; }

    public CallRingAlert RingAlert => Handler<CallRingAlert>();

    public CallbackCalled CallbackCalled => Handler<CallbackCalled>();

    public static CallbackTestHost Start(
        HttpMessageHandler wire, IReadOnlyDictionary<string, string?>? settings = null, HybridCache? cache = null)
    {
        var phone = new FakePhoneSystem();
        var people = new FakePersonDirectory();
        var links = new InMemoryLinkedUserStore();

        var host = TestDeskHost.Start(
            wire,
            hub =>
            {
                hub.AddHandoffs().AddPhone();
                hub.Services.AddSingleton<IPersonDirectory>(people);
                hub.Services.AddSingleton<ILinkedUserStore>(links);
            },
            phone: phone,
            settings: settings,
            cache: cache);

        return new CallbackTestHost(host, phone, people, links);
    }

    /// <summary>Dana as the Phone System, the Person directory, and the Desk link know her; <paramref name="ready"/> is the link's.</summary>
    public void LinkDana(bool ready = true)
    {
        Phone.LineOwners[DanasLine] = "Dana@Example.TEST";
        People.Persons.Add(new PersonCard("person-1", "Dana Test", DanasEmail));
        _ = Links.SaveAsync(new LinkedUser("person-1", DeskStaff.LinkedApp, "3", ready), CancellationToken.None);
    }

    public T Get<T>()
        where T : notnull
        => _host.Get<T>();

    public ValueTask DisposeAsync() => _host.DisposeAsync();

    private T Handler<T>()
        where T : IPhoneCallHandler
        => _host.Get<IEnumerable<IPhoneCallHandler>>().OfType<T>().Single();
}
