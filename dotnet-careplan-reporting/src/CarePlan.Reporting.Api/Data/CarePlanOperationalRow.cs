namespace CarePlan.Reporting.Api.Data;

public sealed class CarePlanOperationalRow
{
    public string Status { get; set; } = "";
    public DateTime CreatedAt { get; set; }
    public DateTime UpdatedAt { get; set; }
    public int ManualRetryCount { get; set; }
}
