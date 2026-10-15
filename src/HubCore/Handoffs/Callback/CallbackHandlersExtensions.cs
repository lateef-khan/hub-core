using HubCore;
using HubCore.Builder;
using HubCore.Handoffs.Callback;

using Microsoft.Extensions.DependencyInjection.Extensions;

namespace Microsoft.Extensions.DependencyInjection;

internal static class CallbackHandlersExtensions
{
    /// <summary>
    /// Registers the ring alert and the handler that assigns the conversation to whoever answers once both the handoffs and the phone are added,
    /// whichever was added first. Each call is scoped: the Implementation's phone client opens a scope per call event.
    /// </summary>
    public static IHubCoreBuilder AddCallbackHandlers(this IHubCoreBuilder builder)
    {
        ArgumentNullException.ThrowIfNull(builder);

        if (!builder.HasFeature(HandoffsExtensions.Feature) || !builder.HasFeature(PhoneExtensions.Feature))
        {
            return builder;
        }

        builder.Services.TryAddScoped<DeskStaff>();
        builder.Services.TryAddScoped<OpenPhoneConversations>();
        builder.Services.TryAddEnumerable(ServiceDescriptor.Scoped<IPhoneCallHandler, CallRingAlert>());
        builder.Services.TryAddEnumerable(ServiceDescriptor.Scoped<IPhoneCallHandler, CallAnswered>());

        return builder;
    }
}
