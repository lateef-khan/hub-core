using System.Collections.Frozen;
using System.Reflection;
using System.Text.Json.Serialization;

namespace HubCore.Access;

/// <summary>The members of a company's Permission enum, in order of strength, and the keys they travel as.</summary>
internal static class PermissionKeys<TPermission>
    where TPermission : struct, Enum
{
    private static readonly FrozenDictionary<TPermission, string> Keys =
        Enum.GetValues<TPermission>().Distinct().ToFrozenDictionary(permission => permission, KeyFromMember);

    private static readonly FrozenDictionary<string, TPermission> ByKey =
        Keys.ToFrozenDictionary(pair => pair.Value, pair => pair.Key, StringComparer.Ordinal);

    /// <summary>Every Permission, the strongest first.</summary>
    public static IReadOnlyList<TPermission> All { get; } = [.. Keys.Keys.Order()];

    /// <summary>
    /// The key a Permission travels as in claims, in policy names and on the wire: the member's
    /// <see cref="JsonStringEnumMemberNameAttribute"/> name when it has one, the member's name otherwise.
    /// </summary>
    public static string KeyOf(TPermission permission) => Keys[permission];

    /// <summary>Reads a key; <see langword="false"/> for one the code no longer has, or a number.</summary>
    public static bool TryParse(string key, out TPermission permission) => ByKey.TryGetValue(key, out permission);

    private static string KeyFromMember(TPermission permission)
    {
        var name = permission.ToString();
        return typeof(TPermission).GetField(name)?.GetCustomAttribute<JsonStringEnumMemberNameAttribute>()?.Name ?? name;
    }
}
