using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Mvc.Testing;
using Xunit;

namespace CarePlan.Reporting.Tests;

public class StartupSecurityTests
{
    [Theory]
    [InlineData("", TestHost.Key)]
    [InlineData("Host=localhost;Database=careplan;Username=careplan_reporting;Password=synthetic", "")]
    [InlineData("Host=localhost;Database=careplan;Username=postgres;Password=synthetic", TestHost.Key)]
    public void MissingCredentialsAndOwnerFallbackAreRefused(string connection, string key)
    {
        using var host=new InvalidHost(connection,key);
        Assert.Throws<InvalidOperationException>(()=>host.CreateClient());
    }
    private sealed class InvalidHost(string connection, string key) : WebApplicationFactory<Program>
    {
        protected override void ConfigureWebHost(IWebHostBuilder builder)
        {
            builder.UseSetting("Reporting:ConnectionString",connection);
            builder.UseSetting("Reporting:ApiKey",key);
        }
    }
}
