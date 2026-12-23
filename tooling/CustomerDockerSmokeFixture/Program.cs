using Legacy.Maliev.CustomerService.Data;
using Legacy.Maliev.CustomerService.Domain;
using Microsoft.EntityFrameworkCore;
using Npgsql;

var connection = Environment.GetEnvironmentVariable("CUSTOMER_SMOKE_ADMIN_CONNECTION")
    ?? throw new InvalidOperationException("Disposable fixture connection absent.");
var parsed = new NpgsqlConnectionStringBuilder(connection);
// Refuse any nonfixture target even if this utility is invoked outside CI.
if (parsed.Host != "customer-db" || parsed.Database != "customer_smoke" ||
    parsed.Username != "customer_smoke_admin" || parsed.Port != 5432)
{
    throw new InvalidOperationException("Disposable fixture target required.");
}

await using var db = new CustomerDbContext(new DbContextOptionsBuilder<CustomerDbContext>()
    .UseNpgsql(connection).Options);
await db.Database.MigrateAsync();
if (await db.Customers.AnyAsync())
{
    throw new InvalidOperationException("Fresh synthetic database required.");
}

db.Customers.Add(new Customer
{
    FirstName = "Synthetic",
    LastName = "Docker Fixture",
    Email = "customer-docker-smoke@example.test",
    InternalRemark = "synthetic-private-smoke-marker"
});
await db.SaveChangesAsync();
if (await db.Customers.CountAsync() != 1)
{
    throw new InvalidOperationException("Exactly one synthetic row required.");
}
Console.WriteLine("Disposable customer schema and seed ready.");
