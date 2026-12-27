set default_transaction_read_only = off;
alter database :"base" reset default_transaction_read_only;
select count(pg_terminate_backend(pid)) from pg_stat_activity where datname = :'base' and pid <> pg_backend_pid();
