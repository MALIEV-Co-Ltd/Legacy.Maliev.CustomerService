using System.Net;
using System.Text.Json;
using Legacy.Maliev.CustomerService.Application.Interfaces;
using Legacy.Maliev.CustomerService.Application.Models;
using Legacy.Maliev.CustomerService.Application.Services;
using Microsoft.AspNetCore.TestHost;
using Moq;

namespace Legacy.Maliev.CustomerService.Tests.Controllers;

/// <summary>Distinguishes invalid customer directory queries from valid queries with no matching page.</summary>
public sealed class CustomerDirectoryQueryHttpTests
{
    /// <summary>Malformed sort and pagination values produce a field error before the directory is read.</summary>
    /// <param name="field">The query parameter that cannot be bound.</param>
    /// <param name="value">A sort outside the contract or an integer outside the supported range.</param>
    /// <returns>A task that completes after checking the validation response.</returns>
    [Theory]
    [InlineData("sort", "Unknown_Ascending")]
    [InlineData("sort", "2147483647")]
    [InlineData("index", "2147483648")]
    [InlineData("size", "-2147483649")]
    public async Task InvalidQuery_ReturnsFieldErrorWithoutReadingDirectory(string field, string value)
    {
        var repository = new Mock<ICustomerRepository>(MockBehavior.Strict);
        var cache = new Mock<ICustomerCache>(MockBehavior.Strict);
        var service = new CustomerApplicationService(repository.Object, cache.Object);
        await using var app = await CompanyTaxOnlyHttpTests.StartAsync(service);
        using var client = app.GetTestClient();
        client.DefaultRequestHeaders.Add("Test-Identity", "allowed");

        using var response = await client.GetAsync($"/customers?{field}={value}");

        Assert.Equal(HttpStatusCode.BadRequest, response.StatusCode);
        Assert.Equal("application/problem+json", response.Content.Headers.ContentType?.MediaType);
        using var details = JsonDocument.Parse(await response.Content.ReadAsStringAsync());
        var error = Assert.Single(details.RootElement.GetProperty("errors").EnumerateObject());
        Assert.Equal(field, error.Name);
        Assert.NotEmpty(error.Value.EnumerateArray());
        repository.VerifyNoOtherCalls();
        cache.VerifyNoOtherCalls();
    }

    /// <summary>Representable paging values reach the repository, even when the resulting page is absent.</summary>
    /// <param name="query">The paging parameters sent with the numeric email sort.</param>
    /// <param name="expectedIndex">The one-based page index passed to the repository.</param>
    /// <param name="expectedSize">The page size passed to the repository.</param>
    /// <returns>A task that completes after checking the delegated query and response.</returns>
    [Theory]
    [InlineData("index=2147483647&size=251", int.MaxValue, 251)]
    [InlineData("index=0&size=-2147483648", 1, 1)]
    public async Task ValidQuery_MissingPageReturnsNotFound(string query, int expectedIndex, int expectedSize)
    {
        var repository = new Mock<ICustomerRepository>(MockBehavior.Strict);
        repository.Setup(value => value.GetCustomersAsync(CustomerSortType.CustomerEmail_Ascending,
            null, expectedIndex, expectedSize, It.IsAny<CancellationToken>()))
            .ReturnsAsync((PaginatedResponse<CustomerResponse>?)null);
        var cache = new Mock<ICustomerCache>(MockBehavior.Strict);
        var service = new CustomerApplicationService(repository.Object, cache.Object);
        await using var app = await CompanyTaxOnlyHttpTests.StartAsync(service);
        using var client = app.GetTestClient();
        client.DefaultRequestHeaders.Add("Test-Identity", "allowed");

        using var response = await client.GetAsync($"/customers?sort=4&{query}");

        Assert.Equal(HttpStatusCode.NotFound, response.StatusCode);
        repository.Verify(value => value.GetCustomersAsync(CustomerSortType.CustomerEmail_Ascending,
            null, expectedIndex, expectedSize, It.IsAny<CancellationToken>()), Times.Once);
        repository.VerifyNoOtherCalls();
        cache.VerifyNoOtherCalls();
    }
}
