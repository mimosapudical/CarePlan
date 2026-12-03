using CarePlan.Reporting.Api.Contracts;
using CarePlan.Reporting.Api.Services;
using Microsoft.AspNetCore.Mvc;

namespace CarePlan.Reporting.Api.Controllers;

[ApiController]
[Route("api/v1/reports")]
public sealed class ReportsController(IOperationalReportService service) : ControllerBase
{
    [HttpGet("operations")]
    public async Task<ActionResult<OperationalReport>> GetOperations(CancellationToken cancellationToken)
    {
        if (Request.Query.Any(x => x.Value.Count != 1 || x.Key is not ("from" or "to" or "stale_minutes"))
            || !ReportRequest.TryParse(Request.Query["from"], Request.Query["to"],
                Request.Query.ContainsKey("stale_minutes") ? Request.Query["stale_minutes"].ToString() : null, out var request))
            return BadRequest(new ReportError { Code = "invalid_parameters", Status = 400 });
        return Ok(await service.GetReportAsync(request!, cancellationToken));
    }
}
