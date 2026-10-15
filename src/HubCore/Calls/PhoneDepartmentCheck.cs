using Microsoft.Extensions.Options;

namespace HubCore.Calls;

/// <summary>Warns so a typo or renumbered queue shows in the log before a caller is sent to it. It never stops the start.</summary>
internal sealed partial class PhoneDepartmentCheck(
    IServiceScopeFactory scopes,
    IOptions<PhoneTransferOptions> transfer,
    ILogger<PhoneDepartmentCheck> logger) : BackgroundService
{
    public async Task<IReadOnlyDictionary<string, string>> CheckOnceAsync(CancellationToken cancellationToken)
    {
        var departments = transfer.Value.Departments;
        foreach (var (department, extension) in departments.Where(d => !PhoneTransferOptions.IsDialable(d.Value.Trim())))
        {
            LogNotDialable(department, extension, PhoneTransferOptions.SectionName);
        }

        if (departments.Count == 0)
        {
            return new Dictionary<string, string>();
        }

        await using var scope = scopes.CreateAsyncScope();
        var numbers = await scope.ServiceProvider.GetRequiredService<IPhoneSystem>().ListExtensionsAsync(cancellationToken)
            .ConfigureAwait(false);

        if (numbers is null)
        {
            return new Dictionary<string, string>();
        }

        var missing = departments.Where(d => !numbers.Contains(d.Value.Trim())).ToDictionary();
        foreach (var (department, extension) in missing)
        {
            LogMissing(department, extension, PhoneTransferOptions.SectionName);
        }

        return missing;
    }

    /// <inheritdoc />
    protected override async Task ExecuteAsync(CancellationToken stoppingToken)
    {
        try
        {
            await CheckOnceAsync(stoppingToken).ConfigureAwait(false);
        }
        catch (Exception e) when (e is not OperationCanceledException)
        {
            LogCheckFailed(e);
        }
    }

    [LoggerMessage(
        Level = LogLevel.Warning,
        Message = "Phone department {Department} names {Extension}, which is not an extension the phone system can dial. Fix {Section}:Departments.")]
    private partial void LogNotDialable(string department, string extension, string section);

    [LoggerMessage(
        Level = LogLevel.Warning,
        Message = "Phone department {Department} transfers to extension {Extension}, which the phone system does not have. Fix {Section}:Departments.")]
    private partial void LogMissing(string department, string extension, string section);

    [LoggerMessage(Level = LogLevel.Warning, Message = "Could not check the phone departments against the phone system.")]
    private partial void LogCheckFailed(Exception failure);
}
