-- ============================================================
-- VASTRYLO HARDENED PRODUCTION DATABASE SCHEMA
-- Copy everything below and click "RUN" in Supabase SQL Editor
-- ============================================================

-- 1. Admin Profiles (linked to Supabase Auth)
CREATE TABLE IF NOT EXISTS public.profiles (
  id UUID REFERENCES auth.users(id) ON DELETE CASCADE PRIMARY KEY,
  email TEXT UNIQUE NOT NULL,
  role TEXT NOT NULL DEFAULT 'customer' CHECK (role IN ('customer', 'admin')),
  created_at TIMESTAMPTZ DEFAULT now()
);

-- 2. Shops Table
CREATE TABLE IF NOT EXISTS public.shops (
  id UUID DEFAULT gen_random_uuid() PRIMARY KEY,
  name TEXT NOT NULL,
  category TEXT NOT NULL,
  tagline TEXT DEFAULT 'Verified Partner Store',
  is_active BOOLEAN DEFAULT true,
  created_at TIMESTAMPTZ DEFAULT now()
);

-- 3. Products Table (Neutral column naming: cod_amount instead of supplier_cost)
CREATE TABLE IF NOT EXISTS public.products (
  id UUID DEFAULT gen_random_uuid() PRIMARY KEY,
  shop_id UUID REFERENCES public.shops(id) ON DELETE SET NULL,
  name TEXT NOT NULL,
  category TEXT NOT NULL,
  mrp INTEGER NOT NULL CHECK (mrp > 0),
  cod_amount INTEGER NOT NULL CHECK (cod_amount > 0),
  advance_upi INTEGER NOT NULL DEFAULT 0 CHECK (advance_upi >= 0),
  price INTEGER NOT NULL CHECK (price > 0),
  stock INTEGER NOT NULL DEFAULT 100 CHECK (stock >= 0),
  description TEXT,
  icon TEXT DEFAULT 'box',
  is_active BOOLEAN DEFAULT true,
  created_at TIMESTAMPTZ DEFAULT now()
);

-- 4. Product Secrets Table (Admin Only via RLS - Hidden from customers)
CREATE TABLE IF NOT EXISTS public.product_secrets (
  product_id UUID REFERENCES public.products(id) ON DELETE CASCADE PRIMARY KEY,
  supplier_url TEXT NOT NULL,
  supplier_notes TEXT,
  updated_at TIMESTAMPTZ DEFAULT now()
);

-- 5. Clients Table
CREATE TABLE IF NOT EXISTS public.clients (
  id UUID DEFAULT gen_random_uuid() PRIMARY KEY,
  name TEXT NOT NULL,
  phone TEXT NOT NULL,
  city TEXT NOT NULL,
  notes TEXT,
  created_at TIMESTAMPTZ DEFAULT now()
);

-- 6. Orders Table (Includes client_ip for rate limiting & UNIQUE UTR protection)
CREATE TABLE IF NOT EXISTS public.orders (
  id TEXT PRIMARY KEY,
  customer_name TEXT NOT NULL,
  phone TEXT NOT NULL,
  address TEXT NOT NULL,
  pincode TEXT NOT NULL,
  client_ip TEXT,
  payment_method TEXT NOT NULL CHECK (payment_method IN ('COD', 'PARTIAL_COD', 'ONLINE')),
  payment_status TEXT NOT NULL DEFAULT 'PENDING' CHECK (payment_status IN ('PENDING', 'VERIFIED', 'PAID', 'FAILED')),
  total_amount INTEGER NOT NULL CHECK (total_amount > 0),
  advance_upi_amount INTEGER NOT NULL DEFAULT 0 CHECK (advance_upi_amount >= 0),
  cod_remaining_amount INTEGER NOT NULL DEFAULT 0 CHECK (cod_remaining_amount >= 0),
  upi_utr TEXT,
  order_status TEXT NOT NULL DEFAULT 'PENDING_VERIFICATION' CHECK (order_status IN ('PENDING_VERIFICATION', 'ACCEPTED', 'SHIPPED', 'CANCELLED')),
  created_at TIMESTAMPTZ DEFAULT now()
);

-- FIX 1: Block UTR Replay Attacks (same UTR cannot be reused across orders)
CREATE UNIQUE INDEX IF NOT EXISTS unique_upi_utr
  ON public.orders (upi_utr)
  WHERE upi_utr IS NOT NULL;

-- Index for fast server-side rate limiting by IP or phone
CREATE INDEX IF NOT EXISTS idx_orders_rate_limit
  ON public.orders (client_ip, phone, created_at DESC);

-- 7. Order Items Table
CREATE TABLE IF NOT EXISTS public.order_items (
  id UUID DEFAULT gen_random_uuid() PRIMARY KEY,
  order_id TEXT REFERENCES public.orders(id) ON DELETE CASCADE,
  product_id UUID REFERENCES public.products(id) ON DELETE SET NULL,
  product_name TEXT NOT NULL,
  quantity INTEGER NOT NULL CHECK (quantity > 0),
  unit_price INTEGER NOT NULL CHECK (unit_price > 0),
  unit_advance_upi INTEGER NOT NULL DEFAULT 0,
  unit_cod_amount INTEGER NOT NULL DEFAULT 0
);

-- FIX 2: Atomic Stock Decrement Function (prevents overselling)
CREATE OR REPLACE FUNCTION public.decrement_product_stock(p_id UUID, qty INTEGER)
RETURNS BOOLEAN
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
DECLARE
  updated_rows INTEGER;
BEGIN
  IF p_id IS NULL OR qty IS NULL OR qty <= 0 THEN
    RAISE EXCEPTION 'INVALID_STOCK_QUANTITY';
  END IF;
  UPDATE public.products
     SET stock = stock - qty
   WHERE id = p_id AND stock >= qty AND is_active = true;
  GET DIAGNOSTICS updated_rows = ROW_COUNT;
  RETURN updated_rows = 1;
END;
$$;
REVOKE ALL ON FUNCTION public.decrement_product_stock(UUID, INTEGER) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.decrement_product_stock(UUID, INTEGER) TO service_role;

-- Atomic order persistence. PostgreSQL executes this function in one transaction:
-- stock, order header and order lines either all commit or all roll back.
CREATE OR REPLACE FUNCTION public.create_order_atomic(p_order JSONB, p_items JSONB)
RETURNS BOOLEAN
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
DECLARE
  item JSONB;
  product_uuid UUID;
  item_qty INTEGER;
BEGIN
  IF jsonb_typeof(p_order) <> 'object'
     OR jsonb_typeof(p_items) <> 'array'
     OR jsonb_array_length(p_items) < 1
     OR jsonb_array_length(p_items) > 15 THEN
    RAISE EXCEPTION 'INVALID_ORDER_PAYLOAD';
  END IF;

  -- Validate and decrement each product. Any failure aborts the entire transaction.
  FOR item IN SELECT value FROM jsonb_array_elements(p_items)
  LOOP
    product_uuid := (item->>'product_id')::UUID;
    item_qty := (item->>'quantity')::INTEGER;
    IF item_qty IS NULL OR item_qty < 1 OR item_qty > 10 THEN
      RAISE EXCEPTION 'INVALID_STOCK_QUANTITY';
    END IF;

    UPDATE public.products
       SET stock = stock - item_qty
     WHERE id = product_uuid
       AND stock >= item_qty
       AND is_active = true;
    IF NOT FOUND THEN
      RAISE EXCEPTION 'INSUFFICIENT_STOCK';
    END IF;
  END LOOP;

  INSERT INTO public.orders (
    id, customer_name, phone, address, pincode, client_ip,
    payment_method, payment_status, total_amount, advance_upi_amount,
    cod_remaining_amount, upi_utr, order_status
  )
  VALUES (
    p_order->>'id', p_order->>'customer_name', p_order->>'phone',
    p_order->>'address', p_order->>'pincode', p_order->>'client_ip',
    p_order->>'payment_method', COALESCE(p_order->>'payment_status', 'PENDING'),
    (p_order->>'total_amount')::INTEGER,
    COALESCE((p_order->>'advance_upi_amount')::INTEGER, 0),
    COALESCE((p_order->>'cod_remaining_amount')::INTEGER, 0),
    NULLIF(p_order->>'upi_utr', ''),
    p_order->>'order_status'
  );

  INSERT INTO public.order_items (
    order_id, product_id, product_name, quantity,
    unit_price, unit_advance_upi, unit_cod_amount
  )
  SELECT
    item->>'order_id',
    (item->>'product_id')::UUID,
    item->>'product_name',
    (item->>'quantity')::INTEGER,
    (item->>'unit_price')::INTEGER,
    COALESCE((item->>'unit_advance_upi')::INTEGER, 0),
    COALESCE((item->>'unit_cod_amount')::INTEGER, 0)
  FROM jsonb_array_elements(p_items) AS x(item);

  RETURN TRUE;
END;
$$;
REVOKE ALL ON FUNCTION public.create_order_atomic(JSONB, JSONB) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.create_order_atomic(JSONB, JSONB) TO service_role;

-- Enable Row Level Security (RLS) on ALL tables
ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.shops ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.products ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.product_secrets ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.clients ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.orders ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.order_items ENABLE ROW LEVEL SECURITY;

-- Helper function to verify Admin role securely on the server
CREATE OR REPLACE FUNCTION public.is_admin()
RETURNS BOOLEAN
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
  SELECT EXISTS (
    SELECT 1 FROM public.profiles
    WHERE id = auth.uid() AND role = 'admin'
  );
$$;
REVOKE ALL ON FUNCTION public.is_admin() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.is_admin() TO authenticated;

-- PUBLIC POLICIES
CREATE POLICY "Public read active shops" ON public.shops
  FOR SELECT USING (is_active = true);

CREATE POLICY "Public read active products" ON public.products
  FOR SELECT USING (is_active = true);

-- ADMIN POLICIES
CREATE POLICY "Admin full access shops" ON public.shops FOR ALL USING (public.is_admin());
CREATE POLICY "Admin full access products" ON public.products FOR ALL USING (public.is_admin());
CREATE POLICY "Admin full access product_secrets" ON public.product_secrets FOR ALL USING (public.is_admin());
CREATE POLICY "Admin full access clients" ON public.clients FOR ALL USING (public.is_admin());
CREATE POLICY "Admin full access orders" ON public.orders FOR ALL USING (public.is_admin());
CREATE POLICY "Admin read order items" ON public.order_items FOR SELECT USING (public.is_admin());
CREATE POLICY "Admin read own profile" ON public.profiles FOR SELECT USING (auth.uid() = id);

-- ============================================================
-- NO SAMPLE PRODUCTS: add real Vastrylo products from the Admin Panel.
-- ============================================================

-- Production hardening: validate price composition and customer data bounds.
ALTER TABLE public.products
  ADD CONSTRAINT products_price_composition_check
  CHECK (price = cod_amount + advance_upi);
ALTER TABLE public.orders
  ADD CONSTRAINT orders_phone_format_check
  CHECK (phone ~ '^[6-9][0-9]{9}$');
ALTER TABLE public.orders
  ADD CONSTRAINT orders_pincode_format_check
  CHECK (pincode ~ '^[0-9]{6}$');

-- Never expose order/customer tables to anonymous visitors.
REVOKE ALL ON public.profiles, public.product_secrets, public.clients,
  public.orders, public.order_items FROM anon;
GRANT SELECT ON public.shops, public.products TO anon;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.shops, public.products,
  public.product_secrets, public.clients, public.orders, public.order_items
  TO authenticated;
