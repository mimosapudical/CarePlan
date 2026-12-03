using System.Globalization;
using System.Text.Json.Serialization;
using System.Xml.Serialization;

namespace CarePlan.Reporting.Api.Contracts;

[XmlRoot("operational_report", Namespace = "")]
public sealed class OperationalReport
{
    [JsonPropertyName("schema_version"), XmlElement("schema_version")]
    public string SchemaVersion { get; set; } = "1.0";
    [JsonPropertyName("from"), XmlElement("from")]
    public string From { get; set; } = "";
    [JsonPropertyName("to"), XmlElement("to")]
    public string To { get; set; } = "";
    [JsonPropertyName("generated_at"), XmlElement("generated_at")]
    public string GeneratedAt { get; set; } = "";
    [JsonPropertyName("stale_minutes"), XmlElement("stale_minutes")]
    public int StaleMinutes { get; set; } = 30;
    [JsonPropertyName("total_jobs"), XmlElement("total_jobs")]
    public long TotalJobs { get; set; } = 0;
    [JsonPropertyName("pending_jobs"), XmlElement("pending_jobs")]
    public long PendingJobs { get; set; } = 0;
    [JsonPropertyName("processing_jobs"), XmlElement("processing_jobs")]
    public long ProcessingJobs { get; set; } = 0;
    [JsonPropertyName("completed_jobs"), XmlElement("completed_jobs")]
    public long CompletedJobs { get; set; } = 0;
    [JsonPropertyName("failed_jobs"), XmlElement("failed_jobs")]
    public long FailedJobs { get; set; } = 0;
    [JsonPropertyName("stale_jobs"), XmlElement("stale_jobs")]
    public long StaleJobs { get; set; } = 0;
    [JsonPropertyName("jobs_with_manual_retries"), XmlElement("jobs_with_manual_retries")]
    public long JobsWithManualRetries { get; set; } = 0;
    [JsonPropertyName("manual_retry_requests_total"), XmlElement("manual_retry_requests_total")]
    public long ManualRetryRequestsTotal { get; set; } = 0;
    public static string Utc(DateTime value) => value.ToUniversalTime().ToString("yyyy-MM-dd'T'HH:mm:ss.ffffff'Z'", CultureInfo.InvariantCulture);
}
