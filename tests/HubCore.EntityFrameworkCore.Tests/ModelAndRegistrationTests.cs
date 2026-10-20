using HubCore.Builder;

using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.Configuration;
using Microsoft.Extensions.DependencyInjection;

using Xunit;

namespace HubCore.EntityFrameworkCore.Tests;

/// <summary>What the Implementation sees of the package: the table in its model, and the port in its services.</summary>
public sealed class ModelAndRegistrationTests
{
    // SQLite has no schemas and drops the name from its model, so the schema is read off a model built without a provider.
    [Theory]
    [InlineData("spirit")]
    [InlineData("acme")]
    [InlineData(null)]
    public void TheTableLandsInTheSchemaTheImplementationNames(string? schema)
    {
        var table = new ModelBuilder().ApplyHubCoreLinkedUsers(schema).Model.FindEntityType(typeof(LinkedUserRow))!;

        Assert.Equal("linked_user", table.GetTableName());
        Assert.Equal(schema, table.GetSchema());
    }

    [Fact]
    public void TheTableIsKeyedOnPersonAndAppWithAUniqueIndexOnAppAndExternalId()
    {
        var table = new ModelBuilder().ApplyHubCoreLinkedUsers().Model.FindEntityType(typeof(LinkedUserRow))!;

        Assert.Equal(["user_id", "app"], table.FindPrimaryKey()!.Properties.Select(p => p.GetColumnName()));
        var index = Assert.Single(table.GetIndexes());
        Assert.True(index.IsUnique);
        Assert.Equal(["app", "external_id"], index.Properties.Select(p => p.GetColumnName()));
    }

    [Fact]
    public async Task UseEfLinkedUserStoreMakesTheEfStoreTheLinkedUserStoreOnTheImplementationsContext()
    {
        using var database = new LinkedUserDatabase();
        var services = new ServiceCollection();
        services.AddDbContext<ImplementationDbContext>(options => options.UseSqlite(database.Connection));
        services.AddHubCore(new ConfigurationBuilder().Build()).UseEfLinkedUserStore<ImplementationDbContext>();
        await using var provider = services.BuildServiceProvider();
        var person = Guid.NewGuid().ToString();

        await using (var scope = provider.CreateAsyncScope())
        {
            var store = scope.ServiceProvider.GetRequiredService<ILinkedUserStore>();
            Assert.IsType<EfLinkedUserStore<ImplementationDbContext>>(store);
            await store.SaveAsync(new LinkedUser(person, "desk", "d1", Ready: true), TestContext.Current.CancellationToken);
        }

        await using var next = provider.CreateAsyncScope();
        Assert.Equal(
            new LinkedUser(person, "desk", "d1", Ready: true),
            await next.ServiceProvider.GetRequiredService<ILinkedUserStore>().GetAsync(person, "desk", TestContext.Current.CancellationToken));
    }
}
