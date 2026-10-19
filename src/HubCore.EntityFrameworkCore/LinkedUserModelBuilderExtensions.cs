using HubCore.EntityFrameworkCore;

namespace Microsoft.EntityFrameworkCore;

/// <summary>Puts the Linked user table into the Implementation's own model.</summary>
public static class LinkedUserModelBuilderExtensions
{
    /// <summary>
    /// Maps the Linked user table, <c>linked_user</c>, into the model. Call it from the Implementation's
    /// <c>OnModelCreating</c>. The table lands in the Implementation's database and schema, and the Implementation's
    /// own migrations create it; Hub Core ships none.
    /// </summary>
    /// <remarks>
    /// The table has the key <c>(user_id, app)</c> and a unique index on <c>(app, external_id)</c>, which are the two
    /// rules of <see cref="HubCore.ILinkedUserStore"/>. It carries no check constraint on <c>app</c> and no foreign
    /// key to the Implementation's user table; add those to the migration if the Implementation wants them.
    /// </remarks>
    /// <param name="modelBuilder">The Implementation's model builder.</param>
    /// <param name="schema">
    /// The schema of the table. Use the Implementation's schema name; <see langword="null"/> uses the context's
    /// default schema.
    /// </param>
    /// <returns>The model builder.</returns>
    public static ModelBuilder ApplyHubCoreLinkedUsers(this ModelBuilder modelBuilder, string? schema = null)
    {
        ArgumentNullException.ThrowIfNull(modelBuilder);

        modelBuilder.Entity<LinkedUserRow>(builder =>
        {
            builder.ToTable("linked_user", schema);
            builder.HasKey(l => new { l.UserId, l.App });
            builder.HasIndex(l => new { l.App, l.ExternalId }).IsUnique();

            builder.Property(l => l.UserId).HasColumnName("user_id");
            builder.Property(l => l.App).HasColumnName("app");
            builder.Property(l => l.ExternalId).HasColumnName("external_id");
            builder.Property(l => l.Ready).HasColumnName("ready").HasDefaultValue(false);
        });

        return modelBuilder;
    }
}
