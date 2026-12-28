-- Read-only export for psql -XAt -f export_history.sql
SELECT json_build_object(
 'beans',coalesce((SELECT json_agg(b) FROM beans b),'[]'::json),
 'orders',coalesce((SELECT json_agg(to_jsonb(o) || jsonb_build_object(
 'items', (SELECT json_agg(l) FROM order_items l WHERE l.order_id=o.id))) FROM orders o),'[]'::json)
);
