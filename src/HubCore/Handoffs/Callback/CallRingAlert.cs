using HubCore.Caching;
using HubCore.Chatwoot.Models;
using HubCore.Desk;
using HubCore.Handoffs.Bot;
using HubCore.Handoffs.Model;

using Microsoft.Extensions.Caching.Hybrid;
using Microsoft.Extensions.Options;

namespace HubCore.Handoffs.Callback;

/// <summary>
/// When a staff phone rings with a Visitor who asked for a person, posts a private note in the Visitor's open Desk
/// conversation that mentions whoever's phone it is.
/// </summary>
internal sealed partial class CallRingAlert(
    DeskPhoneContacts contacts,
    DeskContacts conversations,
    DeskLines lines,
    DeskTeams teams,
    DeskStaff staff,
    VisitorPhone visitorPhone,
    HybridCache cache,
    IOptions<CallbackOptions> options,
    ILogger<CallRingAlert> logger) : IPhoneCallHandler
{
    /// <summary>How long a line in a call is remembered as done. The Phone System sends a ring on two or more events.</summary>
    public static readonly TimeSpan SeenFor = TimeSpan.FromHours(2);

    private const string Told = "told";

    /// <summary>Shared through the second level, so another server skips a line this one told about.</summary>
    private static readonly HybridCacheEntryOptions SeenEntry = new()
    {
        Expiration = SeenFor,
        LocalCacheExpiration = SeenFor,
    };

    /// <summary>
    /// The lines to tell about a call. Inbound, the ones ringing. Outbound, every staff line: the caller's own line
    /// never rings, it goes straight to answered.
    /// </summary>
    /// <param name="call">The call, as one event shows it.</param>
    /// <returns>The lines.</returns>
    public static IEnumerable<PhoneLine> LinesToTell(PhoneCall call)
    {
        ArgumentNullException.ThrowIfNull(call);

        return call.Direction == PhoneDirection.Outbound ? call.Lines : call.Lines.Where(l => l.State == PhoneLineState.Ringing);
    }

    /// <inheritdoc />
    public async Task OnCallAsync(PhoneCall phoneCall, CancellationToken cancellationToken)
    {
        ArgumentNullException.ThrowIfNull(phoneCall);

        var untold = new List<PhoneLine>();

        foreach (var line in LinesToTell(phoneCall))
        {
            if (await cache.PeekAsync<string>(SeenKey(phoneCall, line), cancellationToken).ConfigureAwait(false) is null)
            {
                untold.Add(line);
            }
        }

        if (untold.Count == 0)
        {
            return;
        }

        if (phoneCall.OutsideNumber is { } number
            && await FindOpenConversationAsync(number, cancellationToken).ConfigureAwait(false) is { } conversation)
        {
            var mentions = await MentionsAsync(untold, conversation, cancellationToken).ConfigureAwait(false);
            var note = CallRingNote.Write(phoneCall.Direction == PhoneDirection.Outbound, visitorPhone.Display(number), conversation.Id, mentions);

            await lines.PostNoteAsync(conversation.Id, note, sourceId: null, cancellationToken).ConfigureAwait(false);

            LogPosted(phoneCall.CallId, conversation.Id, mentions.Count);
        }

        foreach (var line in untold)
        {
            await cache.SetAsync(SeenKey(phoneCall, line), Told, SeenEntry, cancellationToken: cancellationToken).ConfigureAwait(false);
        }
    }

    private static string SeenKey(PhoneCall call, PhoneLine line) => $"hub:phone:rang:{call.CallId}:{line.LineId}";

    /// <summary>The newest conversation staff hold, of the contact with the number.</summary>
    private async Task<Conversation?> FindOpenConversationAsync(string e164, CancellationToken cancellationToken)
    {
        if (await contacts.FindAsync(e164, cancellationToken).ConfigureAwait(false) is not { } contact)
        {
            return null;
        }

        return (await conversations.ListConversationsAsync(contact.Id, cancellationToken).ConfigureAwait(false))
            .Where(DeskConversations.StaffHold)
            .MaxBy(c => c.LastActivityAt);
    }

    /// <summary>
    /// The staff whose line it is, matched from their Phone System email to their Person. When none match, the
    /// conversation's team, and then the fallback team. When there is no such team either, nobody: the note still goes.
    /// </summary>
    private async Task<IReadOnlyList<string>> MentionsAsync(
        IReadOnlyList<PhoneLine> ringing, Conversation conversation, CancellationToken cancellationToken)
    {
        var mentioned = new List<DeskStaffMember>();

        foreach (var line in ringing)
        {
            if (await staff.FindAsync(line, cancellationToken).ConfigureAwait(false) is { } member
                && !mentioned.Contains(member))
            {
                mentioned.Add(member);
            }
        }

        if (mentioned.Count > 0)
        {
            return [.. mentioned.Select(CallRingNote.Mention)];
        }

        var team = conversation.Meta?.Team is { } given ? DeskTeam.Of(given) : await FallbackTeamAsync(cancellationToken).ConfigureAwait(false);

        return team is null ? [] : [CallRingNote.Mention(team)];
    }

    private async Task<DeskTeam?> FallbackTeamAsync(CancellationToken cancellationToken)
    {
        if (options.Value.FallbackTeamId is not { } teamId)
        {
            return null;
        }

        return (await teams.ListAsync(cancellationToken).ConfigureAwait(false)).FirstOrDefault(t => t.Id == teamId);
    }

    [LoggerMessage(Level = LogLevel.Information, Message = "Posted the ring note for call {CallId} in conversation {ConversationId} with {Mentions} mentions.")]
    private partial void LogPosted(string callId, int conversationId, int mentions);
}
