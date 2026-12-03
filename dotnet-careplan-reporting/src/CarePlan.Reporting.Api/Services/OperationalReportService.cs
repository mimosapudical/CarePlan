using CarePlan.Reporting.Api.Contracts;
using CarePlan.Reporting.Api.Data;
using Microsoft.EntityFrameworkCore;

namespace CarePlan.Reporting.Api.Services;

public interface IOperationalReportService
{
    Task<OperationalReport> GetReportAsync(ReportRequest request, CancellationToken cancellationToken);
}

public sealed class OperationalReportService(ReportingDbContext db, TimeProvider clock) : IOperationalReportService
{
    // A constant grouping produces no row for an empty cohort; all other cohorts use one SQL statement/snapshot.
    public IQueryable<OperationalReport> Aggregate(ReportRequest request, DateTime cutoff) => db.Rows
        .AsNoTracking().Where(r => r.CreatedAt >= request.From && r.CreatedAt < request.To)
        .GroupBy(r => 1).Select(g => new OperationalReport
        {
            TotalJobs = g.LongCount(),
            PendingJobs = g.Sum(r => r.Status == "pending" ? 1L : 0L),
            ProcessingJobs = g.Sum(r => r.Status == "processing" ? 1L : 0L),
            CompletedJobs = g.Sum(r => r.Status == "completed" ? 1L : 0L),
            FailedJobs = g.Sum(r => r.Status == "failed" ? 1L : 0L),
            StaleJobs = g.Sum(r => (r.Status == "pending" || r.Status == "processing") && r.UpdatedAt < cutoff ? 1L : 0L),
            JobsWithManualRetries = g.Sum(r => r.ManualRetryCount > 0 ? 1L : 0L),
            ManualRetryRequestsTotal = g.Sum(r => (long)r.ManualRetryCount)
        });

    public async Task<OperationalReport> GetReportAsync(ReportRequest request, CancellationToken cancellationToken)
    {
        var now = clock.GetUtcNow().UtcDateTime;
        var result = await Aggregate(request, now.AddMinutes(-request.StaleMinutes)).SingleOrDefaultAsync(cancellationToken)
            ?? new OperationalReport();
        if (result.TotalJobs != result.PendingJobs + result.ProcessingJobs + result.CompletedJobs + result.FailedJobs
            || result.ManualRetryRequestsTotal < result.JobsWithManualRetries)
            throw new InvalidOperationException("Invalid aggregate state.");
        result.From = OperationalReport.Utc(request.From);
        result.To = OperationalReport.Utc(request.To);
        result.GeneratedAt = OperationalReport.Utc(now);
        result.StaleMinutes = request.StaleMinutes;
        return result;
    }
}
