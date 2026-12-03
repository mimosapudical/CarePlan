using Microsoft.EntityFrameworkCore;

namespace CarePlan.Reporting.Api.Data;

public sealed class ReportingDbContext(DbContextOptions<ReportingDbContext> options) : DbContext(options)
{
    public DbSet<CarePlanOperationalRow> Rows => Set<CarePlanOperationalRow>();

    protected override void OnModelCreating(ModelBuilder modelBuilder)
    {
        var row = modelBuilder.Entity<CarePlanOperationalRow>();
        row.HasNoKey().ToView("careplans_careplan", "public");
        row.Property(x => x.Status).HasColumnName("status").HasColumnType("character varying(20)");
        row.Property(x => x.CreatedAt).HasColumnName("created_at").HasColumnType("timestamp with time zone");
        row.Property(x => x.UpdatedAt).HasColumnName("updated_at").HasColumnType("timestamp with time zone");
        row.Property(x => x.ManualRetryCount).HasColumnName("manual_retry_count").HasColumnType("integer");
    }

    public override int SaveChanges(bool acceptAllChangesOnSuccess) => throw new InvalidOperationException("Read-only reporting context.");
    public override int SaveChanges() => throw new InvalidOperationException("Read-only reporting context.");
    public override Task<int> SaveChangesAsync(bool acceptAllChangesOnSuccess, CancellationToken cancellationToken = default)
        => throw new InvalidOperationException("Read-only reporting context.");
    public override Task<int> SaveChangesAsync(CancellationToken cancellationToken = default)
        => throw new InvalidOperationException("Read-only reporting context.");
}
