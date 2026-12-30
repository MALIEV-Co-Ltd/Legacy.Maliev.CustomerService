using System.Net;
using System.Text;
using System.Text.Json;
using Legacy.Maliev.CustomerService.Application.Interfaces;
using Legacy.Maliev.CustomerService.Application.Models;
using Legacy.Maliev.CustomerService.Application.Services;
using Microsoft.AspNetCore.TestHost;
using Moq;

namespace Legacy.Maliev.CustomerService.Tests.Controllers;

/// <summary>Exercises versioned profile reads and instant quotation address requirements over HTTP.</summary>
public sealed class CustomerProfileBoundaryHttpTests
{
    /// <summary>A missing versioned read returns no revision and cannot reuse a cached profile.</summary>
    /// <returns>A task that completes after inspecting the response and repository calls.</returns>
    [Fact]
    public async Task VersionedRead_MissingCustomerReturnsNotFoundWithoutETagOrCacheAccess()
    {
        var repository = new Mock<ICustomerRepository>(MockBehavior.Strict);
        repository.Setup(value => value.GetCustomerVersionedAsync(7, It.IsAny<CancellationToken>()))
            .ReturnsAsync((CustomerVersionedResponse?)null);
        var cache = new Mock<ICustomerCache>(MockBehavior.Strict);
        var service = new CustomerApplicationService(repository.Object, cache.Object);
        await using var app = await CompanyTaxOnlyHttpTests.StartAsync(service);
        using var client = app.GetTestClient();
        client.DefaultRequestHeaders.Add("Test-Identity", "allowed");

        using var response = await client.GetAsync("/customers/7/versioned");

        Assert.Equal(HttpStatusCode.NotFound, response.StatusCode);
        Assert.Null(response.Headers.ETag);
        repository.Verify(value => value.GetCustomerVersionedAsync(7, It.IsAny<CancellationToken>()), Times.Once);
        repository.VerifyNoOtherCalls();
        cache.VerifyNoOtherCalls();
    }

    /// <summary>Incomplete billing or separately required shipping details must never reach profile provisioning.</summary>
    /// <param name="billingLine">The first billing address line.</param>
    /// <param name="billingCountry">The billing country identifier.</param>
    /// <param name="shipToBilling">Whether the billing address is also used for shipping.</param>
    /// <param name="shippingLine">The first shipping address line, or null to omit the separate address.</param>
    /// <param name="shippingCountry">The shipping country identifier when a separate address is supplied.</param>
    /// <returns>A task that completes after verifying the rejection and absence of side effects.</returns>
    [Theory]
    [InlineData(" ", 1, true, null, 0)]
    [InlineData("Billing", 0, true, null, 0)]
    [InlineData("Billing", 1, false, null, 0)]
    [InlineData("Billing", 1, false, "Shipping", 0)]
    [InlineData("Billing", 1, false, " ", 2)]
    public async Task InstantQuotation_IncompleteAddressReturnsBadRequestBeforeProvisioning(
        string billingLine, int billingCountry, bool shipToBilling, string? shippingLine, int shippingCountry)
    {
        var profile = Profile(Address(billingLine, billingCountry), shipToBilling,
            shippingLine is null ? null : Address(shippingLine, shippingCountry));
        var repository = new Mock<ICustomerRepository>(MockBehavior.Strict);
        var cache = new Mock<ICustomerCache>(MockBehavior.Strict);
        var service = new CustomerApplicationService(repository.Object, cache.Object);
        await using var app = await CompanyTaxOnlyHttpTests.StartAsync(service);
        using var client = app.GetTestClient();
        client.DefaultRequestHeaders.Add("Test-Identity", "allowed");
        using var body = new StringContent(JsonSerializer.Serialize(profile), Encoding.UTF8, "application/json");

        using var response = await client.PostAsync("/customers/instant-quotation-profile", body);

        Assert.Equal(HttpStatusCode.BadRequest, response.StatusCode);
        Assert.Equal("Complete instant-quotation customer and billing data is required", await response.Content.ReadAsStringAsync());
        repository.VerifyNoOtherCalls();
        cache.VerifyNoOtherCalls();
    }

    /// <summary>Complete address choices reach the repository once and preserve the selection on the wire.</summary>
    /// <param name="shipToBilling">Whether to omit the separate address and use the billing address for shipping.</param>
    /// <returns>A task that completes after verifying the delegated request and response.</returns>
    [Theory]
    [InlineData(true)]
    [InlineData(false)]
    public async Task InstantQuotation_CompleteAddressesPreserveTheShippingChoice(bool shipToBilling)
    {
        var profile = Profile(Address("Billing", 1), shipToBilling, shipToBilling ? null : Address("Shipping", 2));
        var repository = new Mock<ICustomerRepository>(MockBehavior.Strict);
        repository.Setup(value => value.ProvisionInstantQuotationProfileAsync(profile, It.IsAny<CancellationToken>()))
            .ReturnsAsync(new InstantQuotationCustomerProfileResult(7, true));
        var cache = new Mock<ICustomerCache>(MockBehavior.Strict);
        var service = new CustomerApplicationService(repository.Object, cache.Object);
        await using var app = await CompanyTaxOnlyHttpTests.StartAsync(service);
        using var client = app.GetTestClient();
        client.DefaultRequestHeaders.Add("Test-Identity", "allowed");
        using var body = new StringContent(JsonSerializer.Serialize(profile), Encoding.UTF8, "application/json");

        using var response = await client.PostAsync("/customers/instant-quotation-profile", body);

        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
        using var result = JsonDocument.Parse(await response.Content.ReadAsStringAsync());
        Assert.Equal(7, result.RootElement.GetProperty("CustomerId").GetInt32());
        Assert.True(result.RootElement.GetProperty("CustomerCreated").GetBoolean());
        repository.Verify(value => value.ProvisionInstantQuotationProfileAsync(profile, It.IsAny<CancellationToken>()), Times.Once);
        repository.VerifyNoOtherCalls();
        cache.VerifyNoOtherCalls();
    }

    private static InstantQuotationAddressInput Address(string line, int country) =>
        new(null, line, null, null, null, null, country);

    private static InstantQuotationCustomerProfileRequest Profile(
        InstantQuotationAddressInput billing, bool shipToBilling, InstantQuotationAddressInput? shipping) =>
        new("First", "Last", "quote@example.test", null, null, null, null, billing, shipping, shipToBilling);
}
