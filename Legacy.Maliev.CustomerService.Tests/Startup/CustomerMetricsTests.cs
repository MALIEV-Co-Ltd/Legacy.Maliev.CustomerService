using System.Diagnostics.Metrics;
using System.Globalization;
using System.Net;
using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.AspNetCore.TestHost;
using Microsoft.Extensions.DependencyInjection;
using OpenTelemetry.Metrics;

namespace Legacy.Maliev.CustomerService.Tests.Startup;

/// <summary>Checks the metrics endpoint through the real Customer API using synthetic instruments.</summary>
[Collection("Customer startup process state")]
public sealed class CustomerMetricsTests
{
    /// <summary>Checks that a scrape includes numeric samples when doubles and integers share one meter.</summary>
    /// <returns>A task that completes after checking the counter, gauge and histogram.</returns>
    [Fact]
    public async Task CustomerMetrics_ReturnsCounterGaugeAndHistogramSamples()
    {
        var prefix = $"customer_{Guid.NewGuid():N}";
        using var meter = new Meter(prefix, "1.0.0");
        await using var factory = new WebApplicationFactory<Program>();
        await using var host = factory.WithWebHostBuilder(builder =>
        {
            builder.UseEnvironment("Production");
            foreach (var (key, value) in CustomerStartupProcess.Settings()) builder.UseSetting(key, value);
            builder.ConfigureTestServices(services =>
                services.ConfigureOpenTelemetryMeterProvider(metrics => metrics.AddMeter(meter.Name)));
        });
        using var client = host.CreateClient(new WebApplicationFactoryClientOptions { AllowAutoRedirect = false });

        meter.CreateCounter<long>($"{prefix}_operations").Add(7);
        meter.CreateGauge<double>($"{prefix}_fraction").Record(2.75);
        meter.CreateHistogram<double>($"{prefix}_duration").Record(0.375);

        client.DefaultRequestHeaders.Accept.ParseAdd("text/plain; version=0.0.4");
        using var response = await client.GetAsync("/customer/metrics");
        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
        var body = await response.Content.ReadAsStringAsync();
        var lines = body.Split('\n', StringSplitOptions.TrimEntries | StringSplitOptions.RemoveEmptyEntries);
        Assert.NotEmpty(lines);
        Assert.Equal("text/plain", response.Content.Headers.ContentType?.MediaType);
        AssertSample($"{prefix}_operations_total", 7);
        AssertSample($"{prefix}_fraction", 2.75);
        AssertSample($"{prefix}_duration_count", 1);
        AssertSample($"{prefix}_duration_sum", 0.375);

        void AssertSample(string name, double expected)
        {
            var line = Assert.Single(lines, row => row.StartsWith(name + " ", StringComparison.Ordinal)
                || row.StartsWith(name + "{", StringComparison.Ordinal));
            // Ignore optional scope labels and the optional timestamp after the numeric value.
            var start = line[name.Length] == '{' ? line.IndexOf('}') + 1 : name.Length;
            var value = line[start..].TrimStart().Split(' ', 2)[0];
            Assert.Equal(expected, double.Parse(value, CultureInfo.InvariantCulture));
        }
    }
}
