using Microsoft.Data.Sqlite;
using Microsoft.EntityFrameworkCore;
using Microsoft.EntityFrameworkCore.Diagnostics;

namespace HubCore.EntityFrameworkCore.Tests;

/// <summary>An Implementation's context, as a test stands in for it: it maps the Linked user table and nothing else.</summary>
internal sealed class ImplementationDbContext(DbContextOptions<ImplementationDbContext> options, string? schema = null) : DbContext(options)
{
    protected override void OnModelCreating(ModelBuilder modelBuilder) => modelBuilder.ApplyHubCoreLinkedUsers(schema);
}

/// <summary>
/// One SQLite database in memory, kept open for the test, with the Linked user table created from the model. Each
/// <see cref="Open"/> is a new context on it, as each request of the Implementation gets its own scope.
/// </summary>
internal sealed class LinkedUserDatabase : IDisposable
{
    private readonly SqliteConnection _connection = new("DataSource=:memory:");

    public SqliteConnection Connection => _connection;

    public LinkedUserDatabase()
    {
        _connection.Open();
        using var db = Open();
        db.Database.EnsureCreated();
    }

    public ImplementationDbContext Open(params IInterceptor[] interceptors)
        => new(new DbContextOptionsBuilder<ImplementationDbContext>().UseSqlite(_connection).AddInterceptors(interceptors).Options);

    public void Dispose() => _connection.Dispose();
}
