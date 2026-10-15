using HubCore.Chatwoot;
using HubCore.Chatwoot.Models;

namespace HubCore.Desk;

/// <summary>Lists the custom fields a Desk contact can carry, as the service user.</summary>
internal sealed class DeskContactFields([FromKeyedServices(DeskIdentities.Service)] ChatwootClient service)
{
    /// <summary>Every contact field.</summary>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>Each field's key, name, type, and description.</returns>
    public async Task<IReadOnlyList<DeskContactField>> ListAsync(CancellationToken cancellationToken)
    {
        var definitions = await service.CustomAttributeDefinitions
            .ListAsync(CustomAttributeModel.ContactAttribute, cancellationToken)
            .ConfigureAwait(false);

        return
        [
            .. definitions.Where(d => d.AttributeKey is not null).Select(d => new DeskContactField(
                d.AttributeKey!,
                d.AttributeDisplayName ?? string.Empty,
                d.AttributeDisplayType ?? string.Empty,
                d.AttributeDescription ?? string.Empty)),
        ];
    }
}
