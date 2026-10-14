using System.ComponentModel;

using AgentCore.Application.Tools;
using AgentCore.AspNetCore.DependencyInjection;

using HubCore.Agents;
using HubCore.Calls;
using HubCore.Handoffs.Bot;

namespace Microsoft.Extensions.DependencyInjection;

/// <summary>What Hub Core adds to AgentCore's options: the tools its features bind and the hooks they need.</summary>
public static class HubAgentCoreExtensions
{
    /// <summary>
    /// Binds the tools the Agent's document names under <see cref="HubBindings"/>. Call it where the Implementation fills
    /// <c>AgentCoreOptions</c>. A binding whose feature (<c>AddHandoffs</c>, <c>AddPhone</c>) was not added fails
    /// when the Agent calls it.
    /// </summary>
    /// <param name="options">The options being filled.</param>
    /// <param name="services">
    /// The container. A binding reads its tool out of this when the model calls it, which is long after everything is
    /// built. The tools are scoped, since what is under them talks to the Desk as a scoped client, so each binding opens
    /// a scope for the one call.
    /// </param>
    /// <returns>The same options.</returns>
    public static AgentCoreOptions UseHubTools(this AgentCoreOptions options, IServiceProvider services)
    {
        ArgumentNullException.ThrowIfNull(options);
        ArgumentNullException.ThrowIfNull(services);

        return options
            .Bind(
                HubBindings.RequestHuman,
                (
                    [Description("The phone number check_contact gave back. Empty if the person gave none.")] string? phone,
                    [Description("The email check_contact gave back. Empty if the person gave none.")] string? email,
                    [Description("The id of the team from list_teams whose description fits. Empty if none fits.")] int? teamId,
                    [Description("The contact fields the chat already answered, by the key list_contact_fields gave. Leave out every field the chat did not answer.")] Dictionary<string, string>? contactFields,
                    [Description("What staff read before they call, in the format the handoff skill gives.")] string summary,
                    ToolCallScope scope,
                    CancellationToken cancellationToken)
                    => InScopeAsync<RequestHumanTool, RequestHumanAnswer>(
                        services,
                        tool => tool.AskAsync(scope.ConversationId, new HumanRequest(phone, email, teamId, contactFields, summary), cancellationToken)))
            .Bind(
                HubBindings.BusinessHours,
                (CancellationToken cancellationToken)
                    => InScopeAsync<BusinessHoursTool, BusinessHoursAnswer>(services, tool => tool.ReadAsync(cancellationToken)))
            .Bind(
                HubBindings.KnownContact,
                (ToolCallScope scope, CancellationToken cancellationToken)
                    => InScopeAsync<KnownContactTool, KnownContactAnswer>(services, tool => tool.ReadAsync(scope.ConversationId, cancellationToken)))
            .Bind(
                HubBindings.CheckContact,
                ([Description("The phone number exactly as the person gave it. Empty if they gave none.")] string? phone,
                 [Description("The email exactly as the person gave it. Empty if they gave none.")] string? email)
                    => services.GetRequiredService<CheckContactTool>().Check(phone, email))
            .Bind(
                HubBindings.ListTeams,
                (CancellationToken cancellationToken)
                    => InScopeAsync<ListTeamsTool, ListTeamsAnswer>(services, tool => tool.ListAsync(cancellationToken)))
            .Bind(
                HubBindings.ListContactFields,
                (CancellationToken cancellationToken)
                    => InScopeAsync<ListContactFieldsTool, ListContactFieldsAnswer>(services, tool => tool.ListAsync(cancellationToken)))
            .Bind(HubBindings.EndCall, (ToolCallScope scope) => EndCallTool.End(scope.Channel))
            .Bind(
                HubBindings.TransferToStaff,
                (
                    [Description("The key of the department whose description fits what the caller wants.")] string? department,
                    ToolCallScope scope,
                    CancellationToken cancellationToken)
                    => InScopeAsync<TransferToStaffTool, string>(services, tool => tool.AskAsync(department, scope.Channel, cancellationToken)));
    }

    /// <summary>
    /// Adds the hooks Hub Core needs on every host: <c>EntryAgentHook</c>, which picks the Agent for a route that names
    /// none. The hooks of a feature come with the feature: the thread ownership hook with <c>AddThreads</c>, the hook that
    /// puts each phone call on its Desk thread with <c>AddPhone</c>.
    /// </summary>
    /// <param name="options">The options being filled.</param>
    /// <returns>The same options.</returns>
    public static AgentCoreOptions UseHubHooks(this AgentCoreOptions options)
    {
        ArgumentNullException.ThrowIfNull(options);

        return options.UseHooks<EntryAgentHook>();
    }

    /// <summary>Runs one call of a scoped tool in a scope of its own.</summary>
    private static async Task<TAnswer> InScopeAsync<TTool, TAnswer>(IServiceProvider services, Func<TTool, Task<TAnswer>> call)
        where TTool : notnull
    {
        await using var container = services.GetRequiredService<IServiceScopeFactory>().CreateAsyncScope();

        return await call(container.ServiceProvider.GetRequiredService<TTool>()).ConfigureAwait(false);
    }
}
