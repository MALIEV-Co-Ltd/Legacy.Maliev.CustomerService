using System.Collections.Concurrent;
using System.Data.Common;
using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Text.Json;
using Legacy.Maliev.CustomerService.Domain;
using Microsoft.AspNetCore.Hosting.Server;
using Microsoft.AspNetCore.Hosting.Server.Features;
using Microsoft.EntityFrameworkCore;
using Microsoft.EntityFrameworkCore.Diagnostics;
using Microsoft.Extensions.DependencyInjection;

namespace Legacy.Maliev.CustomerService.Tests.Controllers;

/// <summary>Exercises significant search whitespace and nullable sorting through the customer directory HTTP boundary.</summary>
/// <param name="fixture">The shared fixture providing customer hosts and disposable persistence for these scenarios.</param>
public sealed class CustomerSignificantSearchHttpTests(CustomerDetailAuthorityFixture fixture)
    : IClassFixture<CustomerDetailAuthorityFixture>
{
    private const string Literal = " \u0e0a\u0e34\u0e49\u0e19 ";

    /// <summary>Verifies that whitespace-only query binding retains the unfiltered customer directory.</summary>
    /// <param name="search">The whitespace-only search term submitted through ordinary query binding.</param>
    /// <returns>A task representing completion of the customer directory search, sort, and paging assertions.</returns>
    [Theory]
    [InlineData(" ")]
    [InlineData("\t")]
    public async Task WhitespaceOnly_NormalQueryBindingRetainsUnfilteredList(string search)
    {
        await fixture.ResetAsync();
        await using var host = fixture.Start();
        using var client = fixture.Client(host, "directory");
        using var response = await client.GetAsync(Path(search));
        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
        await AssertPageAsync(response, [1]);
    }

    /// <summary>Verifies literal padded search across source fields without including a plain-text decoy.</summary>
    /// <param name="field">The searchable customer field or related company name populated with padded and plain literals.</param>
    /// <returns>A task representing completion of the customer directory search, sort, and paging assertions.</returns>
    [Theory]
    [InlineData("FirstName")]
    [InlineData("LastName")]
    [InlineData("Email")]
    [InlineData("Mobile")]
    [InlineData("Telephone")]
    [InlineData("Company")]
    public async Task PaddedText_MatchesOnlyStoredLiteralAcrossSourceFields(string field)
    {
        await fixture.ResetAsync();
        int targetId;
        await using (var db = fixture.Context())
        {
            var target = Customer("Target", "target@example.test");
            SetField(target, field, Literal);
            var decoy = Customer("Decoy", "decoy@example.test");
            SetField(decoy, field, Literal.Trim());
            db.Customers.AddRange(target, decoy);
            await db.SaveChangesAsync();
            targetId = target.Id;
        }
        var probe = new LiteralSearchProbe();
        await using var host = fixture.Start(interceptor: probe);
        using var client = fixture.Client(host, "directory");
        var before = await SnapshotAsync();
        using var response = await client.GetAsync(Path(Literal));
        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
        Assert.Contains($"%{Literal}%", probe.Patterns);
        await AssertPageAsync(response, [targetId]);
        Assert.Equal(before, await SnapshotAsync());
    }

    /// <summary>Verifies that a raw authorized terminal encoded search space reaches real Kestrel and PostgreSQL intact.</summary>
    /// <returns>A task representing exact literal LastName search and read-only persistence proof.</returns>
    [Fact]
    public async Task TerminalEncodedLastNamePadding_RawKestrelRequestPreservesLiteralSearch()
    {
        await fixture.ResetAsync();
        int targetId;
        await using (var db = fixture.Context())
        {
            var target = Customer("Target", "target@example.test");
            target.LastName = Literal;
            var decoy = Customer("Decoy", "decoy@example.test");
            decoy.LastName = Literal.Trim();
            db.Customers.AddRange(target, decoy);
            await db.SaveChangesAsync();
            targetId = target.Id;
            await db.Entry(decoy).ReloadAsync();
            Assert.Equal("Decoy " + Literal.Trim(), decoy.FullName);
        }

        var before = await SnapshotAsync();
        var probe = new LiteralSearchProbe();
        await using var host = fixture.Start(interceptor: probe, useKestrel: true);
        using var signed = fixture.Client(host, "directory");
        var addresses = host.Services.GetRequiredService<IServer>().Features.Get<IServerAddressesFeature>();
        Assert.NotNull(addresses);
        var endpoint = new Uri(Assert.Single(addresses.Addresses));
        Assert.True(endpoint.IsLoopback);
        Assert.InRange(endpoint.Port, 1, 65535);
        var authorization = signed.DefaultRequestHeaders.Authorization!;
        var requestTarget = "/customers?search=" + Uri.EscapeDataString(Literal);
        Assert.EndsWith("%20", requestTarget, StringComparison.Ordinal);

        using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(20));
        using var socket = new TcpClient();
        await socket.ConnectAsync(endpoint.Host, endpoint.Port, timeout.Token);
        await using var stream = socket.GetStream();
        // HTTP/1.0 closes the response stream and does not use chunked transfer,
        // allowing inspection of real response bytes without HttpClient URI normalization.
        var request = $"GET {requestTarget} HTTP/1.0\r\nHost: {endpoint.Authority}\r\nAuthorization: {authorization}\r\nConnection: close\r\n\r\n";
        await stream.WriteAsync(Encoding.ASCII.GetBytes(request), timeout.Token);
        using var reader = new StreamReader(stream, Encoding.UTF8);
        var status = await reader.ReadLineAsync(timeout.Token);
        Assert.NotNull(status);
        Assert.StartsWith("HTTP/1.", status, StringComparison.Ordinal);
        Assert.Contains(" 200 ", status, StringComparison.Ordinal);
        string? header;
        while (!string.IsNullOrEmpty(header = await reader.ReadLineAsync(timeout.Token)))
        {
            Assert.False(header.StartsWith("Transfer-Encoding:", StringComparison.OrdinalIgnoreCase)
                && header.Contains("chunked", StringComparison.OrdinalIgnoreCase));
        }
        var body = await reader.ReadToEndAsync(timeout.Token);
        using var response = new HttpResponseMessage(HttpStatusCode.OK)
        {
            Content = new StringContent(body, Encoding.UTF8, "application/json")
        };
        Assert.Contains($"%{Literal}%", probe.Patterns);
        await AssertPageAsync(response, [targetId]);
        Assert.Equal(before, await SnapshotAsync());
    }

    /// <summary>Verifies that unmatched leading or trailing spaces preserve the directory not-found response.</summary>
    /// <param name="search">The padded term that does not occur literally in the seeded customer data.</param>
    /// <returns>A task representing completion of the customer directory search, sort, and paging assertions.</returns>
    [Theory]
    [InlineData(" detail@example.test")]
    [InlineData("detail@example.test ")]
    [InlineData(" detail@example.test ")]
    public async Task AbsentLeadingTrailingOrBothSpaces_ReturnSourceNotFound(string search)
    {
        await fixture.ResetAsync();
        await using var host = fixture.Start();
        using var client = fixture.Client(host, "directory");
        var before = await SnapshotAsync();
        using var response = await client.GetAsync(Path(search));
        Assert.Equal(HttpStatusCode.NotFound, response.StatusCode);
        Assert.Equal(before, await SnapshotAsync());
    }

    /// <summary>Verifies independent results and paging when alternating padded and plain search terms.</summary>
    /// <returns>A task representing completion of the customer directory search, sort, and paging assertions.</returns>
    [Fact]
    public async Task AlternatingPlainAndPaddedText_PreservesIndependentResultSetsAndPaging()
    {
        await fixture.ResetAsync();
        int targetId, decoyId;
        await using (var db = fixture.Context())
        {
            var target = Customer("Target", "target@example.test");
            target.Mobile = Literal;
            var decoy = Customer("Decoy", "decoy@example.test");
            decoy.Mobile = Literal.Trim();
            db.Customers.AddRange(target, decoy);
            await db.SaveChangesAsync();
            targetId = target.Id;
            decoyId = decoy.Id;
        }
        await using var host = fixture.Start();
        using var client = fixture.Client(host, "directory");
        var before = await SnapshotAsync();
        foreach (var search in new[] { Literal, Literal.Trim(), Literal })
        {
            using var response = await client.GetAsync(Path(search));
            Assert.Equal(HttpStatusCode.OK, response.StatusCode);
            await AssertPageAsync(response, search == Literal ? [targetId] : [targetId, decoyId]);
        }
        using var absentPage = await client.GetAsync(Path(Literal) + "&index=2&size=1");
        Assert.Equal(HttpStatusCode.NotFound, absentPage.StatusCode);
        Assert.Equal(before, await SnapshotAsync());
    }

    /// <summary>Verifies that padded numeric search matches an exact identifier or literal text without a plain-text decoy.</summary>
    /// <returns>A task representing completion of the customer directory search, sort, and paging assertions.</returns>
    [Fact]
    public async Task PaddedNumericSearch_PreservesExactIdOrLiteralTextWithoutPlainDecoy()
    {
        await fixture.ResetAsync();
        int literalId;
        await using (var db = fixture.Context())
        {
            var literal = Customer("Literal", "literal@example.test");
            literal.Mobile = " 1 ";
            var decoy = Customer("Decoy", "decoy@example.test");
            decoy.Mobile = "1";
            db.Customers.AddRange(literal, decoy);
            await db.SaveChangesAsync();
            literalId = literal.Id;
        }
        await using var host = fixture.Start();
        using var client = fixture.Client(host, "directory");
        var before = await SnapshotAsync();
        using var response = await client.GetAsync(Path(" 1 "));
        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
        await AssertPageAsync(response, [1, literalId]);
        Assert.Equal(before, await SnapshotAsync());
    }

    /// <summary>Verifies that padded directory searches still enforce normal authorization.</summary>
    /// <param name="authority">The authentication and permission scenario used by the test client.</param>
    /// <param name="status">The expected HTTP response status code.</param>
    /// <returns>A task representing completion of the customer directory search, sort, and paging assertions.</returns>
    [Theory]
    [InlineData("anonymous", HttpStatusCode.Unauthorized)]
    [InlineData("denied", HttpStatusCode.Forbidden)]
    public async Task PaddedSearch_DoesNotBypassNormalDirectoryAuthorization(string authority, HttpStatusCode status)
    {
        await fixture.ResetAsync();
        await using var host = fixture.Start();
        using var client = fixture.Client(host, authority);
        var before = await SnapshotAsync();
        using var response = await client.GetAsync(Path(Literal));
        Assert.Equal(status, response.StatusCode);
        Assert.Equal(before, await SnapshotAsync());
    }

    /// <summary>Verifies source null placement for nullable sort fields across full results and individual pages.</summary>
    /// <param name="field">The nullable company or timestamp field used to arrange the sort cohort.</param>
    /// <param name="sort">The source sort selector sent to the directory endpoint.</param>
    /// <param name="descending">Whether the expected identifier order runs from highest to lowest.</param>
    /// <returns>A task representing completion of the customer directory search, sort, and paging assertions.</returns>
    [Theory]
    [InlineData("Company", "CustomerCompany_Ascending", false)]
    [InlineData("Company", "CustomerCompany_Descending", true)]
    [InlineData("CreatedDate", "CustomerCreatedDate_Ascending", false)]
    [InlineData("CreatedDate", "CustomerCreatedDate_Descending", true)]
    [InlineData("ModifiedDate", "CustomerModifiedDate_Ascending", false)]
    [InlineData("ModifiedDate", "CustomerModifiedDate_Descending", true)]
    public async Task NullableSort_RetainsSourceNullPlacementAcrossListAndPages(string field, string sort, bool descending)
    {
        await fixture.ResetAsync();
        const string cohort = "NullSortFixture";
        var firstDate = new DateTime(2020, 1, 1, 0, 0, 0, DateTimeKind.Unspecified);
        int[] ids;
        await using (var db = fixture.Context())
        {
            var customers = Enumerable.Range(0, 4)
                .Select(index => Customer(cohort + index, $"null-sort-{index}@example.test"))
                .ToArray();
            for (var index = 0; index < customers.Length; index++)
            {
                customers[index].CreatedDate = firstDate.AddDays(index);
                customers[index].ModifiedDate = firstDate.AddDays(index);
                if (index > 0)
                {
                    customers[index].Company = new Company { Name = new[] { "Alpha", "Bravo", "Charlie" }[index - 1] };
                }
            }
            db.Customers.AddRange(customers);
            await db.SaveChangesAsync();
            ids = customers.Select(customer => customer.Id).ToArray();
            var nullableCustomer = db.Customers.Where(customer => customer.Id == ids[0]);
            if (field == "CreatedDate")
            {
                Assert.Equal(1, await nullableCustomer.ExecuteUpdateAsync(setters => setters.SetProperty(customer => customer.CreatedDate, (DateTime?)null)));
            }
            else if (field == "ModifiedDate")
            {
                Assert.Equal(1, await nullableCustomer.ExecuteUpdateAsync(setters => setters.SetProperty(customer => customer.ModifiedDate, (DateTime?)null)));
            }
        }
        await using (var readback = fixture.Context())
        {
            var storedRows = await readback.Customers.AsNoTracking().Where(customer => ids.Contains(customer.Id))
                .Select(customer => new
                {
                    customer.Id,
                    customer.CompanyId,
                    CompanyName = customer.Company == null ? null : customer.Company.Name,
                    customer.CreatedDate,
                    customer.ModifiedDate
                }).ToArrayAsync();
            Assert.Equal(ids.OrderBy(id => id), storedRows.Select(customer => customer.Id).OrderBy(id => id));
            var rowsById = storedRows.ToDictionary(customer => customer.Id);
            var stored = ids.Select(id => rowsById[id]).ToArray();
            Assert.Null(stored[0].CompanyId);
            Assert.Equal(new string?[] { null, "Alpha", "Bravo", "Charlie" }, stored.Select(customer => customer.CompanyName).ToArray());
            Assert.Equal(Enumerable.Range(0, 4).Select(index => field == "CreatedDate" && index == 0 ? (DateTime?)null : firstDate.AddDays(index)).ToArray(),
                stored.Select(customer => customer.CreatedDate).ToArray());
            Assert.Equal(Enumerable.Range(0, 4).Select(index => field == "ModifiedDate" && index == 0 ? (DateTime?)null : firstDate.AddDays(index)).ToArray(),
                stored.Select(customer => customer.ModifiedDate).ToArray());
            Assert.True(await readback.Customers.AsNoTracking().AnyAsync(customer => customer.Id == 1));
        }
        var expected = descending ? ids.Reverse().ToArray() : ids;
        await using var host = fixture.Start();
        using var client = fixture.Client(host, "directory");
        var before = await SnapshotAsync();
        var path = Path(cohort) + "&sort=" + sort;
        using (var response = await client.GetAsync(path))
        {
            Assert.Equal(HttpStatusCode.OK, response.StatusCode);
            await AssertNullSortPageAsync(response, expected, 1, 1, ids[0], field);
        }
        for (var index = 1; index <= expected.Length; index++)
        {
            using var response = await client.GetAsync(path + $"&index={index}&size=1");
            Assert.Equal(HttpStatusCode.OK, response.StatusCode);
            await AssertNullSortPageAsync(response, [expected[index - 1]], index, 4, ids[0], field);
        }
        using var absentPage = await client.GetAsync(path + "&index=5&size=1");
        Assert.Equal(HttpStatusCode.NotFound, absentPage.StatusCode);
        Assert.Equal(before, await SnapshotAsync());
    }

    private static async Task AssertNullSortPageAsync(HttpResponseMessage response, int[] ids, int index, int pages, int nullId, string field)
    {
        using var json = JsonDocument.Parse(await response.Content.ReadAsStringAsync());
        var page = json.RootElement;
        Assert.Equal(4, page.GetProperty("TotalRecords").GetInt32());
        Assert.Equal(index, page.GetProperty("PageIndex").GetInt32());
        Assert.Equal(pages, page.GetProperty("TotalPages").GetInt32());
        Assert.Equal(index < pages, page.GetProperty("HasNextPage").GetBoolean());
        Assert.Equal(index > 1, page.GetProperty("HasPreviousPage").GetBoolean());
        Assert.False(page.TryGetProperty("items", out _));
        var items = page.GetProperty("Items").EnumerateArray().ToArray();
        Assert.Equal(ids, items.Select(item => item.GetProperty("Id").GetInt32()).ToArray());
        foreach (var item in items)
        {
            Assert.False(item.TryGetProperty("id", out _));
            Assert.False(item.TryGetProperty("InternalRemark", out _));
            Assert.False(item.TryGetProperty("PasswordHash", out _));
            if (item.GetProperty("Id").GetInt32() == nullId)
            {
                Assert.False(item.TryGetProperty(field, out _));
                if (field == "Company") Assert.False(item.TryGetProperty("CompanyId", out _));
            }
        }
    }

    private async Task<string> SnapshotAsync()
    {
        await using var db = fixture.Context();
        return JsonSerializer.Serialize(new
        {
            Customers = await db.Customers.AsNoTracking().OrderBy(row => row.Id).Select(row => new
            {
                row.Id,
                row.FirstName,
                row.LastName,
                row.FullName,
                row.Email,
                row.Mobile,
                row.Telephone,
                row.Fax,
                row.DateOfBirth,
                row.InternalRemark,
                row.CompanyId,
                row.BillingAddressId,
                row.ShippingAddressId,
                row.CreatedDate,
                row.ModifiedDate
            }).ToArrayAsync(),
            Companies = await db.Companies.AsNoTracking().OrderBy(row => row.Id).Select(row => new
            {
                row.Id,
                row.Name,
                row.TaxNumber,
                row.Registrar,
                row.CreatedDate,
                row.ModifiedDate
            }).ToArrayAsync(),
            Addresses = await db.Addresses.AsNoTracking().OrderBy(row => row.Id).Select(row => new
            {
                row.Id,
                row.Building,
                row.AddressLine1,
                row.AddressLine2,
                row.City,
                row.State,
                row.PostalCode,
                row.CountryId,
                row.CreatedDate,
                row.ModifiedDate
            }).ToArrayAsync()
        });
    }

    // TestServer canonicalizes terminal whitespace in the request URI. Preserve the
    // encoded value before an ignored parameter; the separate raw Kestrel test
    // above still proves terminal encoded whitespace through actual transport.
    private static string Path(string search) => "/customers?search=" + Uri.EscapeDataString(search) + "&_fixture=1";

    private sealed class LiteralSearchProbe : DbCommandInterceptor
    {
        private readonly ConcurrentQueue<string> patterns = new();

        public string[] Patterns => patterns.ToArray();

        public override ValueTask<InterceptionResult<DbDataReader>> ReaderExecutingAsync(
            DbCommand command,
            CommandEventData eventData,
            InterceptionResult<DbDataReader> result,
            CancellationToken cancellationToken = default)
        {
            if (command.CommandText.Contains("ILIKE", StringComparison.OrdinalIgnoreCase))
            {
                foreach (DbParameter parameter in command.Parameters)
                {
                    if (parameter.Value is string value && value.Contains('%'))
                    {
                        patterns.Enqueue(value);
                    }
                }
            }
            return base.ReaderExecutingAsync(command, eventData, result, cancellationToken);
        }
    }

    private static Customer Customer(string name, string email) => new() { FirstName = name, LastName = "Control", Email = email };

    private static void SetField(Customer customer, string field, string value)
    {
        switch (field)
        {
            case "FirstName": customer.FirstName = value; break;
            case "LastName": customer.LastName = value; break;
            case "Email": customer.Email = value; break;
            case "Mobile": customer.Mobile = value; break;
            case "Telephone": customer.Telephone = value; break;
            case "Company": customer.Company = new Company { Name = value }; break;
            default: throw new ArgumentOutOfRangeException(nameof(field));
        }
    }

    private static async Task AssertPageAsync(HttpResponseMessage response, int[] ids)
    {
        using var json = JsonDocument.Parse(await response.Content.ReadAsStringAsync());
        var page = json.RootElement;
        Assert.Equal(ids.Length, page.GetProperty("TotalRecords").GetInt32());
        Assert.Equal(1, page.GetProperty("PageIndex").GetInt32());
        Assert.Equal(1, page.GetProperty("TotalPages").GetInt32());
        Assert.False(page.GetProperty("HasNextPage").GetBoolean());
        var items = page.GetProperty("Items").EnumerateArray().ToArray();
        Assert.Equal(ids, items.Select(item => item.GetProperty("Id").GetInt32()).ToArray());
        foreach (var item in items)
        {
            Assert.False(item.TryGetProperty("InternalRemark", out _));
            Assert.False(item.TryGetProperty("PasswordHash", out _));
        }
    }
}
