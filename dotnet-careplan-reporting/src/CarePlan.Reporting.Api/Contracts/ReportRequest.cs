using System.Globalization;
using System.Text.RegularExpressions;

namespace CarePlan.Reporting.Api.Contracts;

public sealed record ReportRequest(DateTime From, DateTime To, int StaleMinutes)
{
    private static readonly Regex Timestamp = new(
        @"\A\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-]\d{2}:\d{2})\z",
        RegexOptions.CultureInvariant, TimeSpan.FromMilliseconds(100));

    public static bool TryParse(string? from, string? to, string? stale, out ReportRequest? request)
    {
        request = null;
        if (!ParseTimestamp(from, out var start) || !ParseTimestamp(to, out var end)) return false;
        if (start >= end || end - start > TimeSpan.FromDays(31)) return false;
        var minutes = 30;
        if (stale is not null && (!int.TryParse(stale, NumberStyles.None, CultureInfo.InvariantCulture, out minutes)
            || minutes is < 1 or > 1440)) return false;
        request = new(start, end, minutes);
        return true;
    }

    private static bool ParseTimestamp(string? value, out DateTime utc)
    {
        utc = default;
        if (value is null || value.Length > 40 || value.EndsWith("-00:00", StringComparison.Ordinal) || !Timestamp.IsMatch(value)
            || !DateTimeOffset.TryParse(value, CultureInfo.InvariantCulture, DateTimeStyles.None, out var parsed)) return false;
        utc = parsed.UtcDateTime;
        return true;
    }
}
