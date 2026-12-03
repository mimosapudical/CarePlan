using CarePlan.Reporting.Api.Contracts;
using CarePlan.Reporting.Api.Data;
using Microsoft.EntityFrameworkCore;
using Xunit;

namespace CarePlan.Reporting.Tests;

public class OperationalReportTests
{
    public const string From = "2026-12-01T00:00:00Z";
    public const string To = "2026-12-02T00:00:00Z";
    [Theory]
    [InlineData(null, To, null)]
    [InlineData(From, null, null)]
    [InlineData("no", To, null)]
    [InlineData("2026-12-01T00:00:00", To, null)]
    [InlineData("2026-02-30T00:00:00Z", To, null)]
    [InlineData("2026-12-01T00:00:00Z\n", To, null)]
    [InlineData("2026-12-01T00:00:00-00:00", To, null)]
    [InlineData(To, From, null)]
    [InlineData(From, From, null)]
    [InlineData(From, "2027-01-02T00:00:00Z", null)]
    [InlineData(From, To, "1.5")]
    [InlineData(From, To, "0")]
    [InlineData(From, To, "-1")]
    [InlineData(From, To, "1441")]
    [InlineData(From, To, "")]
    public void InvalidParameters(string? from, string? to, string? stale) =>
        Assert.False(ReportRequest.TryParse(from, to, stale, out _));

    [Theory]
    [InlineData(null, 30)] [InlineData("1", 1)] [InlineData("1440", 1440)]
    public void ValidWindow(string? stale, int expected)
    {
        Assert.True(ReportRequest.TryParse(From, To, stale, out var request));
        Assert.Equal(expected, request!.StaleMinutes);
        Assert.Equal(DateTimeKind.Utc, request.From.Kind);
    }

    [Fact]
    public void ExplicitOffsetNormalizesToUtc()
    {
        Assert.True(ReportRequest.TryParse("2026-12-01T08:00:00+08:00", "2026-12-02T08:00:00+08:00", null, out var offset));
        Assert.True(ReportRequest.TryParse(From, To, null, out var utc));
        Assert.Equal(utc, offset);
    }

    [Fact]
    public void Exactly31DaysIsAllowed() => Assert.True(ReportRequest.TryParse(From,"2027-01-01T00:00:00Z",null,out _));

    [Fact]
    public async Task AllSaveOverloadsAreBlockedAndMappingContainsOnlyApprovedColumns()
    {
        using var db = new ReportingDbContext(new DbContextOptionsBuilder<ReportingDbContext>()
            .UseNpgsql("Host=localhost;Database=unused").Options);
        var entity = Assert.Single(db.Model.GetEntityTypes());
        Assert.Null(entity.FindPrimaryKey());
        Assert.Equal(new[] { "CreatedAt", "ManualRetryCount", "Status", "UpdatedAt" }, entity.GetProperties().Select(p => p.Name).Order());
        Assert.Throws<InvalidOperationException>(() => db.SaveChanges());
        Assert.Throws<InvalidOperationException>(() => db.SaveChanges(false));
        await Assert.ThrowsAsync<InvalidOperationException>(() => db.SaveChangesAsync());
        await Assert.ThrowsAsync<InvalidOperationException>(() => db.SaveChangesAsync(false));
    }
}
