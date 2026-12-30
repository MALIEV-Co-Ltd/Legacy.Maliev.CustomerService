# Customer HTTP routes on .NET 11

Use this reference for the current Customer API. The older .NET 10 and 250-record descriptions in the README reflect an earlier revision. The [API project](../Legacy.Maliev.CustomerService.Api/Legacy.Maliev.CustomerService.Api.csproj) targets .NET 11. The [JSON settings](../Legacy.Maliev.CustomerService.Api/Program.cs) preserve PascalCase property names and omit null values.

All routes below require authentication. Missing or invalid authentication returns 401. Insufficient permission returns 403. Prefix each [permission](../Legacy.Maliev.CustomerService.Api/Authorization/CustomerPermissions.cs) in the tables with `legacy-customer.`. For example, listing customers requires `legacy-customer.customers.list`. A dash means the action has no resource path template. The results column lists the principal outcomes for an authorized call.

## Directory and profiles

| Method | Path | Permission | Resource | Results |
|---|---|---|---|---|
| GET | `/customers` | `customers.list` | — | 200 page, 400 invalid query, 404 empty or exhausted |
| GET | `/customers/emails/{email}` | `customers.list` | — | 200 unique match, 404 absent, 500 ambiguous |
| POST | `/customers` | `customers.create` | — | 201 with `GetCustomer` location, 400 invalid input, 409 conflicting key |
| GET | `/customers/{id}` | `customers.read` | `/customers/{id}` | 200 profile, 404 missing |
| PUT | `/customers/{id}` | `customers.update` | `/customers/{id}` | 204 updated, 400 invalid input, 404 missing |
| DELETE | `/customers/{id}` | `customers.delete` | `/customers/{id}` | 204 deleted, 404 missing |
| GET | `/customers/{id}/versioned` | `customers.read` | `/customers/{id}` | 200 with ETag and `no-store`, 404 without ETag |
| PUT | `/customers/{id}/versioned` | `customers.update` | `/customers/{id}` | 204 updated, 400 invalid, 404 missing, 412 stale, 428 missing precondition |
| GET | `/customers/{id}/internal-remark` | `customers.read` | `/customers/{id}` | 200 remark, 404 missing |
| PUT | `/customers/{id}/internal-remark` | `customers.update` | `/customers/{id}` | 204 updated, 404 missing |
| POST | `/customers/instant-quotation-profile` | `customers.create` | — | 200 with customer ID and creation flag, 400 incomplete profile |

### Paging and search

`GET /customers?sort=CustomerId_Ascending&index=1&size=25` requests the first 25 records. Add `search` to filter before paging.

| Query | Current behavior |
|---|---|
| `index` | One-based. Omitted, zero and negative values select page 1. |
| `size` omitted or empty | The page size is the full filtered count. A nonempty result has one page. |
| Positive `size` | Uses the requested size, including values above 250. |
| Zero `size` | Returns 404 even when records match. |
| Negative `size` | Uses a page size of 1. |
| `sort` | Defaults to `CustomerId_Ascending`. Use `CustomerId`, `CustomerCompany`, `CustomerEmail`, `CustomerCreatedDate` or `CustomerModifiedDate` followed by `_Ascending` or `_Descending`. |
| `search` | Blank input leaves the list unfiltered. Nonblank input preserves surrounding spaces. Numeric input can also match a customer ID. |

An unknown sort name, an undefined numeric sort, or an `index` or `size` outside the signed 32-bit range returns 400 with a field-specific error before calling the customer directory repository or cache. Integer values within range follow the paging rules above. For example, `sort=4` selects `CustomerEmail_Ascending`, and `size=251` is valid.

The page contains `Items`, `PageIndex`, `TotalPages`, `TotalRecords`, `HasNextPage` and `HasPreviousPage`. The API returns 404 if no records match or the requested page is past the end. Directory and email lookup are staff operations. The [email lookup](../Legacy.Maliev.CustomerService.Api/Controllers/EmailsController.cs) is a separate named route, `GetCustomerByEmail`. It trims the lookup value and refuses to choose between duplicate matches.

See the [page calculation](../Legacy.Maliev.CustomerService.Data/CustomerRepository.cs), [index and size normalization](../Legacy.Maliev.CustomerService.Application/Services/CustomerApplicationService.cs), [HTTP results](../Legacy.Maliev.CustomerService.Api/Controllers/CustomersController.cs), [query binding cases](../Legacy.Maliev.CustomerService.Tests/Controllers/CustomerDirectoryQueryHttpTests.cs), [paging cases](../Legacy.Maliev.CustomerService.Tests/Controllers/CustomerDefaultPageHttpTests.cs), [search cases](../Legacy.Maliev.CustomerService.Tests/Controllers/CustomerSignificantSearchHttpTests.cs) and [email cases](../Legacy.Maliev.CustomerService.Tests/Controllers/CustomerEmailAmbiguityHttpTests.cs).

### Writes and retries

Ordinary creation accepts an optional `Idempotency-Key`. Supply one nonempty GUID. Repeating the same request as the same actor replays the original 201 and location. A malformed key returns 400. Reuse with a different actor or payload returns 409. For versioned edits, send the single strong ETag from the versioned read as `If-Match`. A stale tag returns 412. A missing tag returns 428.

See [keyed creation](customer-create-replay-contract.md), [replay cases](../Legacy.Maliev.CustomerService.Tests/Data/CustomerCreateReplayPostgresTests.cs), [versioned edits](../Legacy.Maliev.CustomerService.Tests/Controllers/CustomerVersionedAuthorityHttpTests.cs), [missing writes](../Legacy.Maliev.CustomerService.Tests/Controllers/CustomerVersionedMissingHttpTests.cs) and [profile requests](../Legacy.Maliev.CustomerService.Tests/Controllers/CustomerProfileBoundaryHttpTests.cs).

## Addresses and companies

| Method | Path | Permission | Resource | Results |
|---|---|---|---|---|
| GET | `/customers/addresses` | `addresses.list` | — | 200 list, 404 empty |
| POST | `/customers/{customerId}/addresses` | `addresses.create` | `/customers/{customerId}` | 201 with `GetAddress` location, 400 invalid, 404 missing customer |
| GET | `/customers/{customerId}/addresses/{addressId}` | `addresses.read` | `/customers/{customerId}/addresses/{addressId}` | 200 address, 404 absent or unlinked |
| DELETE | `/customers/{customerId}/addresses/{addressId}` | `addresses.delete` | `/customers/{customerId}/addresses/{addressId}` | 204 on service success, 404 absent or unlinked, 500 if a shared reference blocks deletion |
| PUT | `/customers/addresses/{id}` | `addresses.update` | `/addresses/{id}` | 204 updated, 400 invalid, 404 missing |
| POST | `/customers/companies` | `companies.create` | — | 201 with `GetCompany` location, 400 invalid |
| GET | `/customers/companies/{id}` | `companies.read` | `/companies/{id}` | 200 company, 404 missing |
| PUT | `/customers/companies/{id}` | `companies.update` | `/companies/{id}` | 204 updated, 400 invalid, 404 missing |
| DELETE | `/customers/companies/{id}` | `companies.delete` | `/companies/{id}` | 204 deleted, 404 missing, 500 if still referenced |

Creating an address returns its ID. The client must still attach that ID to the customer before a customer-scoped read succeeds. The controller returns 204 when the service reports a successful address deletion. In the database-backed tests, deleting a shared address that customers still reference returns 500 and leaves it intact. An unrelated customer receives 404. Detach a company from all customers before deleting it.

See the [address](../Legacy.Maliev.CustomerService.Api/Controllers/AddressesController.cs) and [company](../Legacy.Maliev.CustomerService.Api/Controllers/CompaniesController.cs) controllers, [HTTP contracts](../Legacy.Maliev.CustomerService.Tests/Controllers/CustomerCrudHttpTests.cs), [address attachment](../Legacy.Maliev.CustomerService.Tests/Controllers/CustomerAddressAttachmentLifecycleHttpTests.cs), [shared deletes](../Legacy.Maliev.CustomerService.Tests/Controllers/CustomerSharedRelationshipHttpTests.cs) and [relationship failures](../Legacy.Maliev.CustomerService.Tests/Controllers/CustomerRelationshipFailureHttpTests.cs).

## Scoped relation edits

All eight actions below start with `/customers/{customerId}/relations` and require `customers.update` on `/customers/{customerId}` **plus** the listed permission. Substitute `billing` or `shipping` for `{kind}`.

| Method | Path suffix | Additional permission | Additional resource |
|---|---|---|---|
| GET | `/company/{companyId}/edit` | `companies.read` | `/companies/{companyId}` |
| GET | `/company/new` | `companies.create` | — |
| PUT | `/company/{companyId}/versioned` | `companies.update` | `/companies/{companyId}` |
| PUT | `/company/new/versioned` | `companies.create` | — |
| GET | `/{kind}/address/{addressId}/edit` | `addresses.read` | `/addresses/{addressId}` |
| GET | `/{kind}/address/new` | `addresses.create` | — |
| PUT | `/{kind}/address/{addressId}/versioned` | `addresses.update` | `/addresses/{addressId}` |
| PUT | `/{kind}/address/new/versioned` | `addresses.create` | — |

GET returns 200 with `ETag` and `X-Customer-ETag`. Send those values back as `If-Match` and `X-Customer-If-Match`, respectively. PUT returns 204 with the new validators and `X-Relation-Id` on success. Missing preconditions return 428 and malformed values return 400. A missing customer returns 404. A mismatched binding returns 404 on read or when writing with current versions. The [repository](../Legacy.Maliev.CustomerService.Data/CustomerRelationRepository.cs) checks the versions before comparing the requested binding. Stale versions return 412, including a retry of a successful creation using the original validators.

See [relation actions](../Legacy.Maliev.CustomerService.Api/Controllers/CustomerRelationsController.cs) and [edit cases](../Legacy.Maliev.CustomerService.Tests/Controllers/CustomerScopedRelationEditHttpTests.cs).

## Quotation profile completion

Only the matching authenticated customer can use `/customers/{id}/instant-quotation-profile-completion`. Employee or service permissions cannot replace ownership. Both actions return 403 for a different owner or an invalid or repeated email claim. The email claim is optional.

| Method | Action | Results |
|---|---|---|
| GET | Read the current profile | 200 with ETag and `no-store, private`, 404 missing |
| POST | Fill missing fields using `If-Match` and `Idempotency-Key` | 200 receipt, 400 invalid, 404 missing, 409 conflicting replay, 412 stale, 428 missing `If-Match` |

For POST, send the ETag from GET in `If-Match` and a single nonempty GUID in standard hyphenated `D` format in `Idempotency-Key`. The [completion store](../Legacy.Maliev.CustomerService.Data/QuotationProfileCompletionStore.cs) checks for a matching replay before evaluating the revision. Both actions return 503 when the required storage capability is unavailable. See the [completion controller](../Legacy.Maliev.CustomerService.Api/Controllers/QuotationProfileCompletionController.cs) and [completion cases](../Legacy.Maliev.CustomerService.Tests/Controllers/QuotationProfileCompletionHttpTests.cs).

## Acceptance scope

This matrix describes the current service and its tests. [Customer #36](https://github.com/MALIEV-Co-Ltd/Legacy.Maliev.CustomerService/issues/36) tracks remaining source history, independent consumer and production-derived local acceptance. [Customer #43](https://github.com/MALIEV-Co-Ltd/Legacy.Maliev.CustomerService/issues/43) tracks directory behavior through the browser and its backend. API tests alone cannot establish those end-to-end results.
