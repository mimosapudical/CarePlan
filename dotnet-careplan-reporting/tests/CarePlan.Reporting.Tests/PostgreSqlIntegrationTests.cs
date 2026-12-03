using System.Data.Common;
using System.Text.Json;
using CarePlan.Reporting.Api.Contracts;
using CarePlan.Reporting.Api.Data;
using CarePlan.Reporting.Api.Services;
using Microsoft.EntityFrameworkCore;
using Microsoft.EntityFrameworkCore.Diagnostics;
using Npgsql;
using Xunit;

[assembly: CollectionBehavior(DisableTestParallelization = true)]
namespace CarePlan.Reporting.Tests;

[Trait("Category", "PostgreSQL")]
public class PostgreSqlIntegrationTests
{
    internal static string Connection => Environment.GetEnvironmentVariable("REPORTING_TEST_CONNECTION")
        ?? throw new InvalidOperationException("Set REPORTING_TEST_CONNECTION after Django migrations, role bootstrap and fixture seed. Use --filter Category!=PostgreSQL for unit-only execution.");
    internal static string Admin => Environment.GetEnvironmentVariable("REPORTING_TEST_ADMIN_CONNECTION")
        ?? throw new InvalidOperationException("Disposable test administrator connection required.");
    internal static ReportRequest Request => new(DateTime.Parse(OperationalReportTests.From).ToUniversalTime(),
        DateTime.Parse(OperationalReportTests.To).ToUniversalTime(),30);

    [Fact]
    public async Task RealAggregateMatchesIndependentOracleAndUsesOneParameterizedCommand()
    {
        var capture = new SqlCapture();
        await using var db = new ReportingDbContext(new DbContextOptionsBuilder<ReportingDbContext>()
            .UseNpgsql(Connection).AddInterceptors(capture).Options);
        var report = await new OperationalReportService(db,new FixedClock()).GetReportAsync(Request,default);
        Assert.Equal(5,report.TotalJobs); Assert.Equal(2,report.PendingJobs); Assert.Equal(1,report.ProcessingJobs);
        Assert.Equal(1,report.CompletedJobs); Assert.Equal(1,report.FailedJobs); Assert.Equal(1,report.StaleJobs);
        Assert.Equal(2,report.JobsWithManualRetries); Assert.Equal(3,report.ManualRetryRequestsTotal);
        Assert.Equal(report.TotalJobs,report.PendingJobs+report.ProcessingJobs+report.CompletedJobs+report.FailedJobs);
        Assert.True(report.StaleJobs<=report.PendingJobs+report.ProcessingJobs);
        Assert.True(report.JobsWithManualRetries<=report.TotalJobs);
        Assert.True(report.ManualRetryRequestsTotal>=report.JobsWithManualRetries);
        var sql=Assert.Single(capture.Commands);
        Assert.Contains("GROUP BY",sql); Assert.Contains("sum(",sql,StringComparison.OrdinalIgnoreCase);
        Assert.Contains("created_at >= @",sql); Assert.Contains("created_at < @",sql);
        foreach(var forbidden in new[]{"payload","care_plan","history","error","patient","provider","SELECT *"})
            Assert.DoesNotContain(forbidden,sql,StringComparison.OrdinalIgnoreCase);
        Assert.True(capture.ParameterCount>=3);
        var evidence=Environment.GetEnvironmentVariable("REPORTING_EVIDENCE_DIR");
        if(evidence is not null) { Directory.CreateDirectory(evidence); await File.WriteAllTextAsync(Path.Combine(evidence,"aggregate_query.sql"),sql); }
        var empty=await new OperationalReportService(db,new FixedClock()).GetReportAsync(
            new ReportRequest(Request.From.AddYears(-1),Request.To.AddYears(-1),30),default);
        Assert.Equal(0,empty.TotalJobs); Assert.Equal(0,empty.ManualRetryRequestsTotal);
    }

    [Fact]
    public async Task RealHttpParityPrivacyReadinessAndUnchangedRows()
    {
        await using var admin=new NpgsqlConnection(Admin); await admin.OpenAsync();
        async Task<string> Snapshot() => (string)(await new NpgsqlCommand(
            "SELECT md5(string_agg(row_to_json(t)::text, '' ORDER BY id)) FROM careplans_careplan t",admin).ExecuteScalarAsync())!;
        var before=await Snapshot();
        using var host=new TestHost(true); using var client=ContentNegotiationTests.Client(host);
        var json=await client.GetStringAsync(ContentNegotiationTests.Query);
        Assert.DoesNotContain("SYNTHETIC_PRIVATE",json);
        Assert.Equal(5,JsonDocument.Parse(json).RootElement.GetProperty("total_jobs").GetInt64());
        client.DefaultRequestHeaders.Accept.ParseAdd("application/xml");
        var xml=await client.GetStringAsync(ContentNegotiationTests.Query);
        Assert.DoesNotContain("SYNTHETIC_PRIVATE",xml);
        var parsed=System.Xml.Linq.XDocument.Parse(xml).Root!.Elements().ToDictionary(e=>e.Name.LocalName,e=>e.Value);
        foreach(var p in JsonDocument.Parse(json).RootElement.EnumerateObject()) Assert.Equal(p.Value.ToString(),parsed[p.Name]);
        client.DefaultRequestHeaders.Accept.Clear();
        Assert.True((await client.GetAsync("/health/ready")).IsSuccessStatusCode);
        Assert.Equal(before,await Snapshot());
        Assert.DoesNotContain("SYNTHETIC_PRIVATE",string.Join('\n',host.Logs));
        Assert.DoesNotContain("Password=",string.Join('\n',host.Logs));
        var evidence=Environment.GetEnvironmentVariable("REPORTING_EVIDENCE_DIR");
        if(evidence is not null)
        {
            Directory.CreateDirectory(evidence);
            await File.WriteAllTextAsync(Path.Combine(evidence,"report_example.json"),json);
            await File.WriteAllTextAsync(Path.Combine(evidence,"report_example.xml"),xml);
            await File.WriteAllTextAsync(Path.Combine(evidence,"reporting_logs.txt"),string.Join('\n',host.Logs));
        }
    }

    [Fact]
    public async Task UnexpectedStatusFailsClosedAndStaleProcessingIsCounted()
    {
        await using var admin=new NpgsqlConnection(Admin); await admin.OpenAsync();
        const string id="00000000-0000-0000-0000-000000000002";
        try
        {
            await new NpgsqlCommand($"UPDATE careplans_careplan SET updated_at='2026-12-02T00:29:59Z' WHERE id='{id}'",admin).ExecuteNonQueryAsync();
            await using var db=new ReportingDbContext(new DbContextOptionsBuilder<ReportingDbContext>().UseNpgsql(Connection).Options);
            var service=new OperationalReportService(db,new FixedClock());
            Assert.Equal(2,(await service.GetReportAsync(Request,default)).StaleJobs);
            await new NpgsqlCommand($"UPDATE careplans_careplan SET status='unexpected' WHERE id='{id}'",admin).ExecuteNonQueryAsync();
            await Assert.ThrowsAsync<InvalidOperationException>(()=>service.GetReportAsync(Request,default));
            using var host=new TestHost(true);using var client=ContentNegotiationTests.Client(host);
            var response=await client.GetAsync(ContentNegotiationTests.Query);
            Assert.Equal(500,(int)response.StatusCode);
            Assert.Contains("internal_error",await response.Content.ReadAsStringAsync());
        }
        finally {await new NpgsqlCommand($"UPDATE careplans_careplan SET status='processing',updated_at='2026-12-02T00:30:00Z' WHERE id='{id}'",admin).ExecuteNonQueryAsync();}
    }

    private sealed class SqlCapture : DbCommandInterceptor
    {
        public List<string> Commands {get;}=[];
        public int ParameterCount {get;private set;}
        public override ValueTask<InterceptionResult<DbDataReader>> ReaderExecutingAsync(DbCommand command,
            CommandEventData eventData,InterceptionResult<DbDataReader> result,CancellationToken cancellationToken=default)
        { Commands.Add(command.CommandText);ParameterCount=command.Parameters.Count;return ValueTask.FromResult(result); }
    }
}
