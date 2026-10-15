using System.Text.Json.Serialization;

namespace HubCore.Chatwoot.Models;

/// <summary>One condition of a filter.</summary>
public sealed class FilterCondition
{
    /// <summary>The attribute, such as <c>status</c>, <c>labels</c>, or a custom attribute's key.</summary>
    public required string AttributeKey { get; init; }

    /// <summary>The operator, such as <c>equal_to</c>, <c>not_equal_to</c>, or <c>contains</c>.</summary>
    public required string FilterOperator { get; init; }

    /// <summary>The values to compare with.</summary>
    public required IReadOnlyList<string> Values { get; init; }

    /// <summary>
    /// How this condition joins the next one, <c>and</c> or <c>or</c>; <see langword="null"/> on the last.
    /// Always sent.
    /// </summary>
    [JsonIgnore(Condition = JsonIgnoreCondition.Never)]
    public string? QueryOperator { get; init; }
}
