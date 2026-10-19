using HubCore.Builder;
using HubCore.EntityFrameworkCore;

using Microsoft.EntityFrameworkCore;

namespace Microsoft.Extensions.DependencyInjection;

/// <summary>Registers the Entity Framework Core Linked user store.</summary>
public static class EfLinkedUserStoreExtensions
{
    /// <summary>
    /// Registers <see cref="EfLinkedUserStore{TContext}"/> as the Linked user store, on the Implementation's own context.
    /// The context must register itself (<c>AddDbContext</c>) and map the table in <c>OnModelCreating</c> with
    /// <see cref="LinkedUserModelBuilderExtensions.ApplyHubCoreLinkedUsers"/>, which is where the schema is named.
    /// </summary>
    /// <typeparam name="TContext">The Implementation's context.</typeparam>
    /// <param name="builder">The Hub Core builder.</param>
    /// <param name="lifetime">The store's lifetime. A store holds the context of its scope, so keep it scoped when the context is.</param>
    /// <returns>The builder.</returns>
    public static IHubCoreBuilder UseEfLinkedUserStore<TContext>(this IHubCoreBuilder builder, ServiceLifetime lifetime = ServiceLifetime.Scoped)
        where TContext : DbContext
        => builder.UseLinkedUserStore<EfLinkedUserStore<TContext>>(lifetime);
}
