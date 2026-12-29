using System.Net;
using System.Text;
using System.Text.Json;
using Legacy.Maliev.CustomerService.Application.Interfaces;
using Legacy.Maliev.CustomerService.Application.Models;
using Legacy.Maliev.CustomerService.Application.Services;
using Microsoft.AspNetCore.TestHost;
using Moq;

namespace Legacy.Maliev.CustomerService.Tests.Controllers;

/// <summary>Checks the HTTP outcome of an edit when the customer no longer exists.</summary>
public sealed class CustomerVersionedMissingHttpTests
{
    /// <summary>Distinguishes a missing profile from a stale revision without retrying or invalidating the cache.</summary>
    /// <returns>A task that completes after the HTTP and application boundary checks.</returns>
    [Fact]
    public async Task VersionedWrite_MissingCustomerReturnsNotFoundWithoutRetryOrCacheChanges()
    {
        var profile = new UpsertCustomerRequest("First", "Last", null, null, null, "edit@example.test", null, null, null, null);
        var repository = new Mock<ICustomerRepository>(MockBehavior.Strict);
        repository.Setup(value => value.UpdateCustomerIfRevisionAsync(7, profile, 42, It.IsAny<CancellationToken>()))
            .ReturnsAsync(CustomerRevisionUpdateResult.NotFound);
        var cache = new Mock<ICustomerCache>(MockBehavior.Strict);
        var service = new CustomerApplicationService(repository.Object, cache.Object);
        await using var app = await CompanyTaxOnlyHttpTests.StartAsync(service);
        using var client = app.GetTestClient();
        using var request = new HttpRequestMessage(HttpMethod.Put, "/customers/7/versioned")
        {
            Content = new StringContent(JsonSerializer.Serialize(profile), Encoding.UTF8, "application/json")
        };
        request.Headers.Add("Test-Identity", "allowed");
        request.Headers.Add("If-Match", "\"0000002a\"");

        using var response = await client.SendAsync(request);

        Assert.Equal(HttpStatusCode.NotFound, response.StatusCode);
        Assert.Null(response.Headers.ETag);
        repository.Verify(value => value.UpdateCustomerIfRevisionAsync(7, profile, 42, It.IsAny<CancellationToken>()), Times.Once);
        repository.VerifyNoOtherCalls();
        cache.VerifyNoOtherCalls();
    }
}
