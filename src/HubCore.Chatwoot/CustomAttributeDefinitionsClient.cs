using System.Globalization;

using HubCore.Chatwoot.Models;

namespace HubCore.Chatwoot;

/// <summary>The custom attributes the account defines, through the Application API.</summary>
public sealed class CustomAttributeDefinitionsClient
{
    private readonly ChatwootConnection connection;

    internal CustomAttributeDefinitionsClient(ChatwootConnection connection) => this.connection = connection;

    /// <summary>The custom attributes defined for contacts or for conversations.</summary>
    /// <param name="attributeModel">Contacts' or conversations'.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The definitions.</returns>
    /// <exception cref="ChatwootApiException">Chatwoot refused the call.</exception>
    public Task<IReadOnlyList<CustomAttributeDefinition>> ListAsync(
        CustomAttributeModel attributeModel, CancellationToken cancellationToken = default)
        => connection.SendAsync<IReadOnlyList<CustomAttributeDefinition>>(
            HttpMethod.Get,
            connection.Account(string.Create(CultureInfo.InvariantCulture, $"custom_attribute_definitions?attribute_model={(int)attributeModel}")),
            body: null,
            ChatwootCredential.Application,
            cancellationToken);
}
