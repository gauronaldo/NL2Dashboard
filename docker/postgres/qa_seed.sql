CREATE TABLE public.sales (id integer PRIMARY KEY, area text NOT NULL, category text NOT NULL, amount numeric NOT NULL);
INSERT INTO public.sales VALUES (1, 'north', 'A', 120), (2, 'north', 'B', 80), (3, 'south', 'A', 700);
CREATE ROLE qa_reader LOGIN PASSWORD 'qa_reader_only';
GRANT USAGE ON SCHEMA public TO qa_reader;
GRANT SELECT ON public.sales TO qa_reader;
ALTER ROLE qa_reader SET default_transaction_read_only = on;
ANALYZE public.sales;
