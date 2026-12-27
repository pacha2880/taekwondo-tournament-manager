set default_transaction_read_only = off;
alter database :"base" reset default_transaction_read_only;
select count(pg_terminate_backend(pid)) from pg_stat_activity where datname = :'base' and usename = current_user and pid <> pg_backend_pid();
