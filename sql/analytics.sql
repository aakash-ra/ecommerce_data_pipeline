-- Summary: total products, customers, carts and inventory stock value
SELECT (SELECT COUNT(*) FROM products) AS total_products,
       (SELECT COUNT(*) FROM customers) AS total_customers,
       (SELECT COUNT(*) FROM carts) AS total_carts,
       (SELECT COALESCE(SUM(stock_value), 0) FROM products) AS total_inventory_stock_value;


--top 10 products che price wise
SELECT product_id, name, category, price
FROM products
ORDER BY price DESC, product_id
LIMIT 10;


--top 10 products by total quantity che
SELECT p.product_id, p.name, SUM(ci.quantity) AS total_quantity
FROM cart_items ci
JOIN products p ON p.product_id = ci.product_id
GROUP BY p.product_id, p.name
ORDER BY total_quantity DESC, p.product_id
LIMIT 10;


--cart amount customer wise che
SELECT c.customer_id, c.full_name, COUNT(ca.cart_id) AS cart_count,
       COALESCE(SUM(ca.cart_total), 0) AS total_cart_amount
FROM customers c
LEFT JOIN carts ca ON ca.customer_id = c.customer_id
GROUP BY c.customer_id, c.full_name
ORDER BY total_cart_amount DESC, c.customer_id;

--product statistics ni summary
SELECT COUNT(*) AS total_products, ROUND(AVG(price), 2) AS average_price,
       MIN(price) AS min_price, MAX(price) AS max_price, SUM(stock) AS total_stock,
       COALESCE(SUM(stock_value), 0) AS inventory_value
FROM products;


--category wise product che aa 
SELECT category, COUNT(*) AS product_count, ROUND(AVG(price), 2) AS average_price
FROM products
GROUP BY category
ORDER BY category;


--low stock mate che aa
SELECT product_id, name, category, brand, price, discount_percentage,
       rating, stock, discounted_price, stock_value, availability
FROM products
WHERE stock < 10
ORDER BY stock, product_id;