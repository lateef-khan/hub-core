using HubCore.Builder;

using Microsoft.AspNetCore.Http;
using Microsoft.AspNetCore.OpenApi;
using Microsoft.OpenApi;

namespace Microsoft.Extensions.DependencyInjection;

/// <summary>
/// The OpenAPI document this host describes itself with.
/// </summary>
public static class OpenApiExtensions
{
    /// <summary>Adds the document, shaped the way the generated client needs it.</summary>
    /// <param name="builder">The Hub Core builder.</param>
    /// <returns>The same builder.</returns>
    public static IHubCoreBuilder AddHubOpenApi(this IHubCoreBuilder builder)
    {
        ArgumentNullException.ThrowIfNull(builder);

        if (builder.TryAddFeature("OpenApi"))
        {
            builder.Services.AddOpenApi(options =>
            {
                // Only a route that was given an operation id belongs to the client. AgentCore's own routes (the AG-UI
                // history and file links) are read by the AG-UI runtime, and a generated client for them would be wrong
                // rather than merely unused.
                options.ShouldInclude = description =>
                    description.ActionDescriptor.EndpointMetadata.OfType<IEndpointNameMetadata>().Any();
                options.AddSchemaTransformer(NumbersAreNumbersAsync);
            });
        }

        return builder;
    }

    /// <summary>
    /// Takes <c>string</c> back out of every numeric type union.
    /// </summary>
    /// <remarks>
    /// Web defaults let a number be read from a string, so the generator describes every
    /// <c>int</c> as <c>["integer", "string"]</c> and the browser gets <c>number | string</c> on
    /// every count, id and quantity in the API. The host never writes one as a string, and this
    /// only edits the document — what the host accepts is untouched.
    /// </remarks>
    /// <param name="schema">One schema in the document.</param>
    /// <param name="context">Which type it came from.</param>
    /// <param name="cancellationToken">Cancels the transform.</param>
    /// <returns>A completed task.</returns>
    private static Task NumbersAreNumbersAsync(
        IOpenApiSchema schema,
        OpenApiSchemaTransformerContext context,
        CancellationToken cancellationToken)
    {
        if (schema is OpenApiSchema concrete
            && concrete.Type is { } type
            && type.HasFlag(JsonSchemaType.String)
            && (type.HasFlag(JsonSchemaType.Integer) || type.HasFlag(JsonSchemaType.Number)))
        {
            concrete.Type = type & ~JsonSchemaType.String;
            concrete.Pattern = null;
        }

        return Task.CompletedTask;
    }
}
