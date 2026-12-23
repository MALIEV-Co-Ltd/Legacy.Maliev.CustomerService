SELECT jsonb_build_object(
    'customers', COALESCE((SELECT jsonb_agg(to_jsonb(c) ORDER BY c."ID") FROM "Customer" c), '[]'::jsonb),
    'companies', COALESCE((SELECT jsonb_agg(to_jsonb(c) ORDER BY c."ID") FROM "Company" c), '[]'::jsonb),
    'addresses', COALESCE((SELECT jsonb_agg(to_jsonb(a) ORDER BY a."ID") FROM "Address" a), '[]'::jsonb),
    'createOperations', (SELECT count(*) FROM "CustomerCreateOperation"),
    'migrations', (SELECT jsonb_agg("MigrationId" ORDER BY "MigrationId") FROM "__EFMigrationsHistory")
);
