using HubCore.TestKit;

using Microsoft.Extensions.Logging;

using Xunit;

namespace HubCore.Tests.TestKit;

public sealed class CapturingLoggerTests
{
    private const int Writers = 4;
    private const int EntriesPerWriter = 50_000;

    [Fact]
    public async Task EntriesCanBeReadWhileOtherThreadsStillLog()
    {
        var logger = new CapturingLogger<object>();
        var writing = true;

        var writers = Enumerable.Range(0, Writers)
            .Select(_ => Task.Factory.StartNew(
                () =>
                {
                    for (var i = 0; i < EntriesPerWriter; i++)
                    {
                        logger.Log(LogLevel.Information, default, i, null, (number, _) => $"entry {number}");
                    }
                },
                TestContext.Current.CancellationToken,
                TaskCreationOptions.LongRunning,
                TaskScheduler.Default))
            .ToArray();
        var allWritten = Task.WhenAll(writers).ContinueWith(_ => writing = false, TaskScheduler.Default);

        while (Volatile.Read(ref writing))
        {
            // A read that races a write must not throw "Collection was modified".
            foreach (var entry in logger.Entries)
            {
                _ = entry.Level;
            }
        }

        await allWritten;
        await Task.WhenAll(writers);

        Assert.Equal(Writers * EntriesPerWriter, logger.Entries.Count);
    }
}
