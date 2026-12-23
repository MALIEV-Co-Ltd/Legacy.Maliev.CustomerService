SELECT current_setting('transaction_read_only') = 'on'
   AND has_table_privilege(current_user, '"Customer"', 'SELECT')
   AND NOT has_table_privilege(current_user, '"Customer"', 'INSERT')
   AND NOT has_table_privilege(current_user, '"Customer"', 'UPDATE')
   AND NOT has_table_privilege(current_user, '"Customer"', 'DELETE')
   AND NOT has_schema_privilege(current_user, 'public', 'CREATE');
