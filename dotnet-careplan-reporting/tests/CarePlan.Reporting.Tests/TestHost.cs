using CarePlan.Reporting.Api.Contracts;
using CarePlan.Reporting.Api.Services;
using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.DependencyInjection.Extensions;
using Microsoft.Extensions.Logging;
using System.Collections.Concurrent;

namespace CarePlan.Reporting.Tests;

public sealed class FixedClock : TimeProvider
{
    public override DateTimeOffset GetUtcNow() => DateTimeOffset.Parse("2026-12-02T01:00:00Z");
}

public sealed class TestHost(bool realDatabase = false, bool unavailable = false) : WebApplicationFactory<Program>
{
    public const string Key = "synthetic-internal-reporting-key-32-characters";
    public ConcurrentQueue<string> Logs { get; } = new();
    protected override void ConfigureWebHost(IWebHostBuilder builder)
    {
        builder.UseSetting("Reporting:ApiKey", Key);
        builder.UseSetting("Reporting:ConnectionString", unavailable
            ? "Host=127.0.0.1;Port=1;Database=unavailable;Username=careplan_reporting;Password=synthetic"
            : Environment.GetEnvironmentVariable("REPORTING_TEST_CONNECTION")
              ?? "Host=127.0.0.1;Database=unused;Username=careplan_reporting;Password=synthetic");
        builder.ConfigureServices(services =>
        {
            services.AddLogging(logging => logging.AddProvider(new LogCapture(Logs)));
            services.RemoveAll<TimeProvider>();
            services.AddSingleton<TimeProvider>(new FixedClock());
            if (!realDatabase)
            {
                services.RemoveAll<IOperationalReportService>();
                services.AddScoped<IOperationalReportService, StubReport>();
            }
        });
    }
    private sealed class LogCapture(ConcurrentQueue<string> messages) : ILoggerProvider
    {
        public ILogger CreateLogger(string categoryName) => new Capture(messages);
        public void Dispose() { }
        private sealed class Capture(ConcurrentQueue<string> messages) : ILogger
        {
            public IDisposable? BeginScope<TState>(TState state) where TState : notnull => null;
            public bool IsEnabled(LogLevel level) => true;
            public void Log<TState>(LogLevel level, EventId eventId, TState state, Exception? exception,
                Func<TState, Exception?, string> formatter) => messages.Enqueue(formatter(state, exception) + (exception?.ToString() ?? ""));
        }
    }
    private sealed class StubReport : IOperationalReportService
    {
        public Task<OperationalReport> GetReportAsync(ReportRequest r, CancellationToken cancellationToken) =>
            Task.FromResult(new OperationalReport { From = OperationalReport.Utc(r.From), To = OperationalReport.Utc(r.To),
                GeneratedAt = "2026-12-02T01:00:00.000000Z", StaleMinutes = r.StaleMinutes,
                TotalJobs = 5, PendingJobs = 2, ProcessingJobs = 1, CompletedJobs = 1, FailedJobs = 1,
                StaleJobs = 1, JobsWithManualRetries = 2, ManualRetryRequestsTotal = 3 });
    }
}
