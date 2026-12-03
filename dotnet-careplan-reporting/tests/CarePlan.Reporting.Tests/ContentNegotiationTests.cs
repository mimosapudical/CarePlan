using System.Net;
using System.Text.Json;
using System.Xml.Linq;
using Xunit;

namespace CarePlan.Reporting.Tests;

public class ContentNegotiationTests
{
    public const string Query = "/api/v1/reports/operations?from=2026-12-01T00:00:00Z&to=2026-12-02T00:00:00Z";
    internal static HttpClient Client(TestHost host, bool auth = true)
    {
        var client = host.CreateClient();
        if (auth) client.DefaultRequestHeaders.Add("X-Reporting-Key", TestHost.Key);
        return client;
    }
    [Theory]
    [InlineData(null, "application/json", 200)]
    [InlineData("application/json", "application/json", 200)]
    [InlineData("application/xml", "application/xml", 200)]
    [InlineData("text/csv", "application/json", 406)]
    public async Task Negotiates(string? accept, string mediaType, int status)
    {
        using var host = new TestHost(); using var client = Client(host);
        if (accept is not null) client.DefaultRequestHeaders.Accept.ParseAdd(accept);
        var response = await client.GetAsync(Query);
        Assert.Equal(status, (int)response.StatusCode);
        Assert.Equal(mediaType, response.Content.Headers.ContentType!.MediaType);
        Assert.Contains("no-store", response.Headers.CacheControl!.ToString());
    }
    [Fact]
    public async Task JsonXmlSemanticParity()
    {
        using var host = new TestHost(); using var client = Client(host);
        var json = JsonDocument.Parse(await client.GetStringAsync(Query));
        client.DefaultRequestHeaders.Accept.ParseAdd("application/xml");
        var xml = XDocument.Parse(await client.GetStringAsync(Query));
        Assert.Equal("operational_report", xml.Root!.Name.LocalName);
        Assert.Equal("", xml.Root.Name.NamespaceName);
        var actual = xml.Root.Elements().ToDictionary(e => e.Name.LocalName, e => e.Value);
        Assert.Equal(json.RootElement.EnumerateObject().Count(), actual.Count);
        foreach (var field in json.RootElement.EnumerateObject()) Assert.Equal(field.Value.ToString(), actual[field.Name]);
        Assert.EndsWith("Z", actual["generated_at"]);
    }
    [Theory]
    [InlineData("",400)] [InlineData("?from=bad&to=bad",400)]
    [InlineData("?from=2026-12-01T00:00:00Z&to=2026-12-02T00:00:00Z&stale_minutes=x",400)]
    [InlineData("?from=2026-12-01T00:00:00Z&to=2026-12-02T00:00:00Z&from=bad",400)]
    public async Task InvalidHttpParameters(string query, int status)
    {
        using var host = new TestHost(); using var client = Client(host);
        var response = await client.GetAsync("/api/v1/reports/operations" + query);
        Assert.Equal(status,(int)response.StatusCode);
        var body = JsonDocument.Parse(await response.Content.ReadAsStringAsync());
        Assert.Equal("invalid_parameters",body.RootElement.GetProperty("code").GetString());
    }
    [Fact]
    public async Task AuthenticationAndVerb()
    {
        using var host = new TestHost(); using var client = Client(host, false);
        Assert.Equal(HttpStatusCode.Unauthorized, (await client.GetAsync(Query)).StatusCode);
        client.DefaultRequestHeaders.Add("X-Reporting-Key",TestHost.Key);
        Assert.Equal(HttpStatusCode.MethodNotAllowed, (await client.PostAsync(Query, null)).StatusCode);
        Assert.Equal(HttpStatusCode.OK, (await client.GetAsync("/health/live")).StatusCode);
    }
    [Fact]
    public async Task DatabaseFailureIsSafeAndLivenessSurvives()
    {
        using var host = new TestHost(true, true); using var client = Client(host);
        foreach (var path in new[] {Query,"/health/ready"})
        {
            var response = await client.GetAsync(path);
            Assert.Equal(HttpStatusCode.ServiceUnavailable,response.StatusCode);
            var body=await response.Content.ReadAsStringAsync();
            Assert.Contains("database_unavailable",body);
            Assert.DoesNotContain("Password",body); Assert.DoesNotContain("SELECT",body);
        }
        Assert.Equal(HttpStatusCode.OK,(await client.GetAsync("/health/live")).StatusCode);
        var logs=string.Join('\n',host.Logs);
        Assert.DoesNotContain("Password",logs); Assert.DoesNotContain("SELECT",logs);
        var evidence=Environment.GetEnvironmentVariable("REPORTING_EVIDENCE_DIR");
        if(evidence is not null)
        {
            Directory.CreateDirectory(evidence);
            await File.WriteAllTextAsync(Path.Combine(evidence,"outage_logs.txt"),logs);
        }
    }
}
