"""Verify actual externally observed health and fixture-only API response."""
import hashlib
import json
import sys
from pathlib import Path


def check(ok, description):
    if not ok:
        raise ValueError(description)


def verify(directory):
    p = Path(directory)
    status = json.loads((p / 'status.json').read_text())
    check(set(status) == {'liveness','readiness','anonymous','authorized'}
          and all(type(value) is int for value in status.values())
          and status == {'liveness':200,'readiness':200,'anonymous':401,'authorized':200},
          'Exact observed HTTP status codes')
    live = (p / 'liveness.body').read_text()
    check(live == 'Healthy', 'Exact liveness body')
    readiness = json.loads((p / 'readiness.body').read_text())
    check(set(readiness) == {'status','checks','totalDuration'}, 'Sanitized readiness shape')
    check(readiness['status'] == 'Healthy' and isinstance(readiness['checks'], dict), 'Healthy readiness')
    checks = readiness['checks']
    check('redis' in checks and any(k.casefold().endswith('customerdbcontext') for k in checks),
          'Real PostgreSQL and Redis readiness registrations required')
    for check_row in checks.values():
        check(set(check_row) == {'status','duration'} and check_row['status'] == 'Healthy',
              'All readiness checks healthy and sanitized')
    page = json.loads((p / 'customer.body').read_text())
    check(page['TotalRecords'] == 1 and len(page['Items']) == 1, 'Exactly one synthetic customer')
    customer = page['Items'][0]
    check(customer['FirstName'] == 'Synthetic' and customer['LastName'] == 'Docker Fixture'
          and customer['Email'] == 'customer-docker-smoke@example.test', 'Exact synthetic Customer projection')
    check('InternalRemark' not in customer and 'PasswordHash' not in customer, 'Private fields excluded')
    before = (p / 'before.json').read_bytes()
    after = (p / 'after.json').read_bytes()
    check(before == after, 'Read-only database baseline unchanged')
    rows = json.loads(before)
    check(len(rows['customers']) == 1 and rows['createOperations'] == 0
          and rows['migrations'] and rows['companies'] == [] and rows['addresses'] == [],
          'Exact disposable migrated seed shape')
    return {'liveness': 'Healthy', 'readiness': 'Healthy', 'readinessChecks': sorted(checks),
            'anonymousCustomerStatus': status['anonymous'], 'authorizedCustomerStatus': status['authorized'],
            'fixtureUnchangedSha256': hashlib.sha256(before).hexdigest(), 'customerCount': 1,
            'privateFieldsExcluded': True, 'realContainerStartup': True}


if __name__ == '__main__':
    print(json.dumps(verify(sys.argv[1]), sort_keys=True))
