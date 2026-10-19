using Microsoft.EntityFrameworkCore;
using Microsoft.EntityFrameworkCore.Diagnostics;

using Xunit;

namespace HubCore.EntityFrameworkCore.Tests;

/// <summary>The store against the rules <see cref="ILinkedUserStore"/> states, on a real relational provider.</summary>
public sealed class EfLinkedUserStoreTests : IDisposable
{
    private const string Desk = "desk";
    private const string Erp = "erp";

    private readonly LinkedUserDatabase _database = new();

    private static CancellationToken Cancel => TestContext.Current.CancellationToken;

    public void Dispose() => _database.Dispose();

    [Fact]
    public async Task ASavedLinkedUserIsReadBackWhole()
    {
        var person = NewPerson();
        await using var db = _database.Open();
        var store = new EfLinkedUserStore<ImplementationDbContext>(db);

        var result = await store.SaveAsync(new LinkedUser(person, Desk, "desk-1", Ready: true), Cancel);

        Assert.Equal(LinkResult.Saved, result);
        Assert.Equal(new LinkedUser(person, Desk, "desk-1", Ready: true), await store.GetAsync(person, Desk, Cancel));
    }

    [Fact]
    public async Task ASavedLinkedUserIsFoundByItsExternalIdInThatAppOnly()
    {
        var person = NewPerson();
        await using var db = _database.Open();
        var store = new EfLinkedUserStore<ImplementationDbContext>(db);
        await store.SaveAsync(new LinkedUser(person, Desk, "shared-id", Ready: false), Cancel);

        Assert.Equal(person, (await store.FindByExternalIdAsync(Desk, "shared-id", Cancel))!.PersonId);
        Assert.Null(await store.FindByExternalIdAsync(Erp, "shared-id", Cancel));
    }

    [Fact]
    public async Task NothingStoredIsNullAndAnEmptyList()
    {
        var person = NewPerson();
        await using var db = _database.Open();
        var store = new EfLinkedUserStore<ImplementationDbContext>(db);

        Assert.Null(await store.GetAsync(person, Desk, Cancel));
        Assert.Null(await store.FindByExternalIdAsync(Desk, "nobody", Cancel));
        Assert.Empty(await store.ListAsync(person, Cancel));
    }

    [Fact]
    public async Task APersonWithLinkedUsersInTwoAppsListsBothAndNotAnotherPersonsOwn()
    {
        var person = NewPerson();
        var other = NewPerson();
        await using var db = _database.Open();
        var store = new EfLinkedUserStore<ImplementationDbContext>(db);
        await store.SaveAsync(new LinkedUser(person, Desk, "d1", Ready: true), Cancel);
        await store.SaveAsync(new LinkedUser(person, Erp, "e1", Ready: false), Cancel);
        await store.SaveAsync(new LinkedUser(other, Desk, "d2", Ready: true), Cancel);

        var listed = await store.ListAsync(person, Cancel);

        Assert.Equal(
            [new LinkedUser(person, Desk, "d1", Ready: true), new LinkedUser(person, Erp, "e1", Ready: false)],
            [.. listed.OrderBy(l => l.App)]);
    }

    [Fact]
    public async Task SavingAgainForTheSamePersonAndAppReplacesTheLinkedUser()
    {
        var person = NewPerson();
        await using var db = _database.Open();
        var store = new EfLinkedUserStore<ImplementationDbContext>(db);
        await store.SaveAsync(new LinkedUser(person, Desk, "old", Ready: false), Cancel);

        var result = await store.SaveAsync(new LinkedUser(person, Desk, "new", Ready: true), Cancel);

        Assert.Equal(LinkResult.Saved, result);
        Assert.Equal([new LinkedUser(person, Desk, "new", Ready: true)], await store.ListAsync(person, Cancel));
        Assert.Null(await store.FindByExternalIdAsync(Desk, "old", Cancel));
    }

    [Fact]
    public async Task AnAppUserAnotherPersonHoldsIsTakenByAnotherPersonAndNothingIsSaved()
    {
        var first = NewPerson();
        var second = NewPerson();
        await using var db = _database.Open();
        var store = new EfLinkedUserStore<ImplementationDbContext>(db);
        await store.SaveAsync(new LinkedUser(first, Desk, "shared", Ready: true), Cancel);

        var result = await store.SaveAsync(new LinkedUser(second, Desk, "shared", Ready: true), Cancel);

        Assert.Equal(LinkResult.TakenByAnotherPerson, result);
        await using var check = _database.Open();
        Assert.Equal([Guid.Parse(first)], await check.Set<LinkedUserRow>().Where(l => l.ExternalId == "shared").Select(l => l.UserId).ToListAsync(Cancel));
        Assert.Empty(await store.ListAsync(second, Cancel));
    }

    [Fact]
    public async Task AnAppUserAnotherPersonHoldsIsFreeInAnotherApp()
    {
        var first = NewPerson();
        var second = NewPerson();
        await using var db = _database.Open();
        var store = new EfLinkedUserStore<ImplementationDbContext>(db);
        await store.SaveAsync(new LinkedUser(first, Desk, "shared", Ready: true), Cancel);

        var result = await store.SaveAsync(new LinkedUser(second, Erp, "shared", Ready: true), Cancel);

        Assert.Equal(LinkResult.Saved, result);
    }

    [Fact]
    public async Task ALinkSavedByAnotherRequestFirstIsSavedOver()
    {
        var person = NewPerson();
        await using var first = _database.Open();
        await using var second = _database.Open();
        var firstStore = new EfLinkedUserStore<ImplementationDbContext>(first);
        var secondStore = new EfLinkedUserStore<ImplementationDbContext>(second);

        // Both requests find no row for the Person; the first one saves, so the second one's insert clashes.
        Assert.Null(await secondStore.GetAsync(person, Desk, Cancel));
        await firstStore.SaveAsync(new LinkedUser(person, Desk, "d1", Ready: false), Cancel);
        var result = await secondStore.SaveAsync(new LinkedUser(person, Desk, "d1", Ready: true), Cancel);

        Assert.Equal(LinkResult.Saved, result);
        await using var check = _database.Open();
        Assert.Equal(new LinkedUser(person, Desk, "d1", Ready: true), await new EfLinkedUserStore<ImplementationDbContext>(check).GetAsync(person, Desk, Cancel));
    }

    [Fact]
    public async Task ALinkRemovedAfterItWasReadIsNotPutBack()
    {
        var person = NewPerson();
        await using var db = _database.Open();
        var store = new EfLinkedUserStore<ImplementationDbContext>(db);
        await store.SaveAsync(new LinkedUser(person, Desk, "d1", Ready: false), Cancel);
        var read = (await store.GetAsync(person, Desk, Cancel))!;

        await using (var other = _database.Open())
        {
            await new EfLinkedUserStore<ImplementationDbContext>(other).DeleteAsync(person, Desk, Cancel);
        }

        await Assert.ThrowsAsync<DbUpdateConcurrencyException>(() => store.SaveAsync(read with { Ready = true }, Cancel));
        await using var check = _database.Open();
        Assert.Null(await new EfLinkedUserStore<ImplementationDbContext>(check).GetAsync(person, Desk, Cancel));
    }

    [Fact]
    public async Task ALinkReplacedByAnotherRequestIsReadWithItsNewValues()
    {
        var person = NewPerson();
        await using var db = _database.Open();
        var store = new EfLinkedUserStore<ImplementationDbContext>(db);
        await store.SaveAsync(new LinkedUser(person, Desk, "desk-5", Ready: false), Cancel);
        Assert.NotNull(await store.GetAsync(person, Desk, Cancel));

        await using (var other = _database.Open())
        {
            var otherStore = new EfLinkedUserStore<ImplementationDbContext>(other);
            await otherStore.DeleteAsync(person, Desk, Cancel);
            await otherStore.SaveAsync(new LinkedUser(person, Desk, "desk-7", Ready: false), Cancel);
        }

        var replaced = new LinkedUser(person, Desk, "desk-7", Ready: false);
        Assert.Equal(replaced, await store.GetAsync(person, Desk, Cancel));
        Assert.Equal([replaced], await store.ListAsync(person, Cancel));
        Assert.Equal(replaced, await store.FindByExternalIdAsync(Desk, "desk-7", Cancel));
        Assert.Null(await store.FindByExternalIdAsync(Desk, "desk-5", Cancel));
    }

    [Fact]
    public async Task ALinkReplacedByAnotherRequestIsSavedOverWhole()
    {
        var person = NewPerson();
        await using var db = _database.Open();
        var store = new EfLinkedUserStore<ImplementationDbContext>(db);
        await store.SaveAsync(new LinkedUser(person, Desk, "desk-5", Ready: false), Cancel);
        var read = (await store.GetAsync(person, Desk, Cancel))!;

        await using (var other = _database.Open())
        {
            var otherStore = new EfLinkedUserStore<ImplementationDbContext>(other);
            await otherStore.DeleteAsync(person, Desk, Cancel);
            await otherStore.SaveAsync(new LinkedUser(person, Desk, "desk-7", Ready: false), Cancel);
        }

        await store.SaveAsync(read with { Ready = true }, Cancel);

        await using var check = _database.Open();
        Assert.Equal(new LinkedUser(person, Desk, "desk-5", Ready: true), await new EfLinkedUserStore<ImplementationDbContext>(check).GetAsync(person, Desk, Cancel));
    }

    [Fact]
    public async Task ARereadRefreshesOnlyTheReplacedLinkAmongTheTrackedOnes()
    {
        var person = NewPerson();
        var other = NewPerson();
        await using var db = _database.Open();
        var store = new EfLinkedUserStore<ImplementationDbContext>(db);
        await store.SaveAsync(new LinkedUser(person, Desk, "d1", Ready: false), Cancel);
        await store.SaveAsync(new LinkedUser(person, Erp, "e1", Ready: false), Cancel);
        await store.SaveAsync(new LinkedUser(other, Desk, "d2", Ready: false), Cancel);

        await using (var request = _database.Open())
        {
            await new EfLinkedUserStore<ImplementationDbContext>(request).SaveAsync(new LinkedUser(person, Erp, "e9", Ready: true), Cancel);
        }

        Assert.Equal(
            [new LinkedUser(person, Desk, "d1", Ready: false), new LinkedUser(person, Erp, "e9", Ready: true)],
            [.. (await store.ListAsync(person, Cancel)).OrderBy(l => l.App)]);
        Assert.Equal(new LinkedUser(other, Desk, "d2", Ready: false), await store.GetAsync(other, Desk, Cancel));
    }

    [Fact]
    public async Task ALinkSavedFirstByAnotherRequestForAnUppercasePersonIdIsSavedOver()
    {
        var person = NewPerson().ToUpperInvariant();
        await using var first = _database.Open();
        var firstStore = new EfLinkedUserStore<ImplementationDbContext>(first);

        // The other request saves between this save's lookup and its insert, so the insert clashes.
        await using var second = _database.Open(new BeforeFirstSave(
            () => firstStore.SaveAsync(new LinkedUser(person, Desk, "d1", Ready: false), Cancel)));
        var result = await new EfLinkedUserStore<ImplementationDbContext>(second).SaveAsync(new LinkedUser(person, Desk, "d1", Ready: true), Cancel);

        Assert.Equal(LinkResult.Saved, result);
        await using var check = _database.Open();
        Assert.Equal(new LinkedUser(person.ToLowerInvariant(), Desk, "d1", Ready: true), await new EfLinkedUserStore<ImplementationDbContext>(check).GetAsync(person, Desk, Cancel));
    }

    [Fact]
    public async Task ADeletedLinkedUserIsGoneAndTheOtherAppsStay()
    {
        var person = NewPerson();
        await using var db = _database.Open();
        var store = new EfLinkedUserStore<ImplementationDbContext>(db);
        await store.SaveAsync(new LinkedUser(person, Desk, "d1", Ready: true), Cancel);
        await store.SaveAsync(new LinkedUser(person, Erp, "e1", Ready: true), Cancel);

        await store.DeleteAsync(person, Desk, Cancel);

        Assert.Null(await store.GetAsync(person, Desk, Cancel));
        Assert.NotNull(await store.GetAsync(person, Erp, Cancel));
    }

    [Fact]
    public async Task DeletingALinkedUserThatIsNotThereDoesNothing()
    {
        await using var db = _database.Open();
        var store = new EfLinkedUserStore<ImplementationDbContext>(db);

        await store.DeleteAsync(NewPerson(), Desk, Cancel);
    }

    [Fact]
    public async Task APersonIdThatIsNotAGuidHasNoLinkedUsersAndNothingToDelete()
    {
        await using var db = _database.Open();
        var store = new EfLinkedUserStore<ImplementationDbContext>(db);

        Assert.Null(await store.GetAsync("not-a-guid", Desk, Cancel));
        Assert.Empty(await store.ListAsync("not-a-guid", Cancel));
        await store.DeleteAsync("not-a-guid", Desk, Cancel);
    }

    [Fact]
    public async Task ANullLinkedUserIsRefused()
    {
        await using var db = _database.Open();
        var store = new EfLinkedUserStore<ImplementationDbContext>(db);

        await Assert.ThrowsAsync<ArgumentNullException>(() => store.SaveAsync(null!, Cancel));
    }

    private static string NewPerson() => Guid.NewGuid().ToString();

    private sealed class BeforeFirstSave(Func<Task> run) : SaveChangesInterceptor
    {
        private Func<Task>? _run = run;

        public override async ValueTask<InterceptionResult<int>> SavingChangesAsync(
            DbContextEventData eventData, InterceptionResult<int> result, CancellationToken cancellationToken = default)
        {
            if (Interlocked.Exchange(ref _run, null) is { } action)
            {
                await action();
            }

            return result;
        }
    }
}
