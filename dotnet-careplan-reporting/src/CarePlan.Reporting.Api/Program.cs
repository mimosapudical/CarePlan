using System.Security.Cryptography;
using System.Text;
using CarePlan.Reporting.Api.Contracts;
using CarePlan.Reporting.Api.Data;
using CarePlan.Reporting.Api.Services;
using Microsoft.EntityFrameworkCore;
using Npgsql;

var builder = WebApplication.CreateBuilder(args);
var connection = builder.Configuration["Reporting:ConnectionString"];
var secret = builder.Configuration["Reporting:ApiKey"];
if (string.IsNullOrWhiteSpace(connection) || string.IsNullOrWhiteSpace(secret) || secret.Length < 32)
    throw new InvalidOperationException("Dedicated reporting credentials and an internal key of at least 32 characters are required.");
var cs = new NpgsqlConnectionStringBuilder(connection);
if (cs.Username != "careplan_reporting" || string.IsNullOrWhiteSpace(cs.Password))
    throw new InvalidOperationException("The dedicated reporting login is required.");
cs.Timeout = 5;
cs.CommandTimeout = 10;
cs.MaxPoolSize = 10;
cs.IncludeErrorDetail = false;
builder.Services.AddControllers(options => { options.ReturnHttpNotAcceptable = true; options.RespectBrowserAcceptHeader = true; })
    .AddXmlSerializerFormatters();
builder.Services.AddSingleton(TimeProvider.System);
builder.Services.AddDbContext<ReportingDbContext>(options => options.UseNpgsql(cs.ConnectionString)
    .UseQueryTrackingBehavior(QueryTrackingBehavior.NoTracking));
builder.Services.AddScoped<IOperationalReportService, OperationalReportService>();
var app = builder.Build();

// Fixed error DTOs are JSON for every error, independent of the success representation.
app.Use(async (context, next) =>
{
    context.Response.Headers.CacheControl = "no-store";
    try
    {
        if (context.Request.Path != "/health/live")
        {
            var supplied = context.Request.Headers["X-Reporting-Key"].ToString();
            if (!CryptographicOperations.FixedTimeEquals(SHA256.HashData(Encoding.UTF8.GetBytes(secret)),
                SHA256.HashData(Encoding.UTF8.GetBytes(supplied))))
            {
                await Error(context, 401, "unauthorized");
                return;
            }
        }
        await next();
        if (!context.Response.HasStarted && context.Response.StatusCode >= 400)
        {
            var status = context.Response.StatusCode;
            await Error(context, status, status == 406 ? "not_acceptable" : status == 405 ? "method_not_allowed" : "request_failed");
        }
    }
    catch (OperationCanceledException) when (context.RequestAborted.IsCancellationRequested) { context.Abort(); }
    catch (Exception ex)
    {
        // Do not log provider exceptions: they can contain SQL, connection details or data.
        var unavailable = IsDatabaseUnavailable(ex);
        app.Logger.LogWarning("Reporting request failed with status {Status}", unavailable ? 503 : 500);
        await Error(context, unavailable ? 503 : 500, unavailable ? "database_unavailable" : "internal_error");
    }
});
app.MapGet("/health/live", () => Results.Json(new { status = "live" }));
app.MapGet("/health/ready", async (ReportingDbContext db, CancellationToken token) =>
{
    // Exercise the four-column grant and migrated table, rather than just opening a socket.
    await db.Rows.Select(r => new { r.Status, r.CreatedAt, r.UpdatedAt, r.ManualRetryCount }).Take(1).ToArrayAsync(token);
    return Results.Json(new { status = "ready" });
});
app.MapControllers();
app.Run();

static async Task Error(HttpContext context, int status, string code)
{
    if (context.Response.HasStarted) { context.Abort(); return; }
    context.Response.StatusCode = status;
    await context.Response.WriteAsJsonAsync(new ReportError { Status = status, Code = code }, context.RequestAborted);
}

static bool IsDatabaseUnavailable(Exception exception)
{
    for (Exception? current = exception; current is not null; current = current.InnerException)
        if (current is NpgsqlException or TimeoutException) return true;
    return false;
}

public partial class Program;
