using System.Text.Json.Serialization;
using System.Xml.Serialization;
namespace CarePlan.Reporting.Api.Contracts;
[XmlRoot("report_error", Namespace = "")]
public sealed class ReportError
{
    [JsonPropertyName("code"), XmlElement("code")]
    public string Code { get; set; } = "internal_error";
    [JsonPropertyName("status"), XmlElement("status")]
    public int Status { get; set; }
}
