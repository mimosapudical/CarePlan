using Npgsql;
using Xunit;

namespace CarePlan.Reporting.Tests;

[Trait("Category","PostgreSQL")]
public class ReadOnlySecurityTests
{
    [Fact]
    public async Task ApprovedColumnsAndActualMigratedTypes()
    {
        await using var db=new NpgsqlConnection(PostgreSqlIntegrationTests.Connection); await db.OpenAsync();
        await new NpgsqlCommand("SELECT status,created_at,updated_at,manual_retry_count FROM public.careplans_careplan LIMIT 1",db).ExecuteNonQueryAsync();
        Assert.Equal("on",await new NpgsqlCommand("SHOW default_transaction_read_only",db).ExecuteScalarAsync());
        await using var admin=new NpgsqlConnection(PostgreSqlIntegrationTests.Admin);await admin.OpenAsync();
        var count=await new NpgsqlCommand("SELECT count(*) FROM django_migrations WHERE app='careplans'",admin).ExecuteScalarAsync();
        Assert.Equal(3L,count);
        var types=await new NpgsqlCommand("SELECT string_agg(column_name || ':' || data_type, ',' ORDER BY column_name) FROM information_schema.columns WHERE table_schema='public' AND table_name='careplans_careplan' AND column_name IN ('status','created_at','updated_at','manual_retry_count')",admin).ExecuteScalarAsync();
        Assert.Equal("created_at:timestamp with time zone,manual_retry_count:integer,status:character varying,updated_at:timestamp with time zone",types);
    }

    [Theory]
    [InlineData("SELECT payload FROM public.careplans_careplan")]
    [InlineData("SELECT care_plan FROM public.careplans_careplan")]
    [InlineData("SELECT error FROM public.careplans_careplan")]
    [InlineData("SELECT history FROM public.careplans_careplan")]
    [InlineData("SELECT * FROM public.careplans_patient")]
    [InlineData("SELECT * FROM public.careplans_provider")]
    [InlineData("SELECT * FROM public.careplans_order")]
    [InlineData("INSERT INTO public.careplans_careplan (status) VALUES ('pending')")]
    [InlineData("UPDATE public.careplans_careplan SET status='failed'")]
    [InlineData("DELETE FROM public.careplans_careplan")]
    [InlineData("ALTER TABLE public.careplans_careplan ADD COLUMN forbidden integer")]
    public async Task DatabaseDeniesExcessAccessEvenWithReadOnlyDefaultDisabled(string sql)
    {
        await using var db=new NpgsqlConnection(PostgreSqlIntegrationTests.Connection);await db.OpenAsync();
        await new NpgsqlCommand("SET default_transaction_read_only=off",db).ExecuteNonQueryAsync();
        await using var tx=await db.BeginTransactionAsync();
        var error=await Assert.ThrowsAsync<PostgresException>(async()=>{await new NpgsqlCommand(sql,db,tx).ExecuteNonQueryAsync();});
        Assert.Equal("42501",error.SqlState);
        await tx.RollbackAsync();
        var evidence=Environment.GetEnvironmentVariable("REPORTING_EVIDENCE_DIR");
        if(evidence is not null)
        {
            Directory.CreateDirectory(evidence);
            var file=Path.Combine(evidence,"privilege_checks.json");
            var checks=File.Exists(file) ? System.Text.Json.JsonSerializer.Deserialize<Dictionary<string,string>>(await File.ReadAllTextAsync(file))! : new Dictionary<string,string>();
            checks[sql]=error.SqlState;
            await File.WriteAllTextAsync(file,System.Text.Json.JsonSerializer.Serialize(checks));
        }
    }
}
