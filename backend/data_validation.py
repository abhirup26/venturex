#!/usr/bin/env python3
"""
VentureX Data Validation Script

Validates the SQLite database for:
- Table existence
- Record counts
- Foreign key integrity  
- Data quality (duplicates, nulls, negatives)
- Business logic checks
"""

import sqlite3
import sys
from pathlib import Path

# Add parent to path for imports
sys.path.insert(0, str(Path(__file__).parent))

from app.database import get_connection


def validate_database():
    """Run comprehensive validation checks on the database."""
    
    conn = get_connection()
    conn.row_factory = sqlite3.Row
    
    print("=" * 70)
    print("VENTUREX DATABASE VALIDATION REPORT")
    print("=" * 70)
    print()
    
    # 1. Table existence
    print("1. TABLES CREATED")
    print("-" * 50)
    expected_tables = [
        'city', 'customer', 'product', 'orders', 'order_item', 
        'payment', 'delivery', 'expense', 'competitor', 
        'marketing_campaign', 'discount', 'discount_usage', 'campaign_usage'
    ]
    tables = conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    existing_tables = [t['name'] for t in tables]
    for table in expected_tables:
        status = "✓" if table in existing_tables else "✗"
        print(f"  {status} {table}")
    print()
    
    # 2. Record counts
    print("2. RECORD COUNTS")
    print("-" * 50)
    counts = {}
    counts['city'] = conn.execute('SELECT COUNT(*) FROM city').fetchone()[0]
    counts['customer'] = conn.execute('SELECT COUNT(*) FROM customer').fetchone()[0]
    counts['product'] = conn.execute('SELECT COUNT(*) FROM product').fetchone()[0]
    counts['orders'] = conn.execute('SELECT COUNT(*) FROM orders').fetchone()[0]
    counts['order_item'] = conn.execute('SELECT COUNT(*) FROM order_item').fetchone()[0]
    counts['payment'] = conn.execute('SELECT COUNT(*) FROM payment').fetchone()[0]
    counts['delivery'] = conn.execute('SELECT COUNT(*) FROM delivery').fetchone()[0]
    counts['expense'] = conn.execute('SELECT COUNT(*) FROM expense').fetchone()[0]
    counts['competitor'] = conn.execute('SELECT COUNT(*) FROM competitor').fetchone()[0]
    counts['marketing_campaign'] = conn.execute('SELECT COUNT(*) FROM marketing_campaign').fetchone()[0]
    counts['discount'] = conn.execute('SELECT COUNT(*) FROM discount').fetchone()[0]
    counts['discount_usage'] = conn.execute('SELECT COUNT(*) FROM discount_usage').fetchone()[0]
    counts['campaign_usage'] = conn.execute('SELECT COUNT(*) FROM campaign_usage').fetchone()[0]
    
    for table, count in counts.items():
        print(f"  {table}: {count} records")
    print()
    
    # 3. Foreign key validation
    print("3. FOREIGN KEY VALIDATION")
    print("-" * 50)
    
    validations = []
    
    # Orders -> Customer
    invalid = conn.execute("""
        SELECT COUNT(*) FROM orders o
        LEFT JOIN customer c ON o.customer_id = c.customer_id
        WHERE c.customer_id IS NULL
    """).fetchone()[0]
    validations.append(("Orders with invalid customer_id", invalid))
    
    # Orders -> City
    invalid = conn.execute("""
        SELECT COUNT(*) FROM orders o
        LEFT JOIN city c ON o.city_id = c.id
        WHERE c.id IS NULL
    """).fetchone()[0]
    validations.append(("Orders with invalid city_id", invalid))
    
    # Order items -> Products
    invalid = conn.execute("""
        SELECT COUNT(*) FROM order_item oi
        LEFT JOIN product p ON oi.product_id = p.product_id
        WHERE p.product_id IS NULL
    """).fetchone()[0]
    validations.append(("Order items with invalid product_id", invalid))
    
    # Order items -> Orders
    invalid = conn.execute("""
        SELECT COUNT(*) FROM order_item oi
        LEFT JOIN orders o ON oi.order_id = o.order_id
        WHERE o.order_id IS NULL
    """).fetchone()[0]
    validations.append(("Order items with invalid order_id", invalid))
    
    # Payments -> Orders
    invalid = conn.execute("""
        SELECT COUNT(*) FROM payment p
        LEFT JOIN orders o ON p.order_id = o.order_id
        WHERE o.order_id IS NULL
    """).fetchone()[0]
    validations.append(("Payments with invalid order_id", invalid))
    
    # Deliveries -> Orders
    invalid = conn.execute("""
        SELECT COUNT(*) FROM delivery d
        LEFT JOIN orders o ON d.order_id = o.order_id
        WHERE o.order_id IS NULL
    """).fetchone()[0]
    validations.append(("Deliveries with invalid order_id", invalid))
    
    # Competitors -> Cities
    invalid = conn.execute("""
        SELECT COUNT(*) FROM competitor comp
        LEFT JOIN city c ON comp.city_id = c.id
        WHERE c.id IS NULL
    """).fetchone()[0]
    validations.append(("Competitors with invalid city_id", invalid))
    
    # Discounts in orders -> Discount table
    invalid = conn.execute("""
        SELECT COUNT(*) FROM orders o
        LEFT JOIN discount d ON o.discount_id = d.discount_id
        WHERE o.discount_id IS NOT NULL AND d.discount_id IS NULL
    """).fetchone()[0]
    validations.append(("Orders with invalid discount_id", invalid))
    
    for name, count in validations:
        status = "✓" if count == 0 else "✗"
        print(f"  {status} {name}: {count}")
    print()
    
    # 4. Data integrity checks  
    print("4. DATA INTEGRITY CHECKS")
    print("-" * 50)
    
    # Duplicate IDs
    for table, id_col in [('orders', 'order_id'), ('payment', 'payment_id'), 
                          ('customer', 'customer_id'), ('product', 'product_id'),
                          ('delivery', 'delivery_id'), ('expense', 'expense_id'),
                          ('competitor', 'competitor_id'), ('marketing_campaign', 'campaign_id')]:
        dupes = conn.execute(f"""
            SELECT COUNT(*) FROM (
                SELECT {id_col}, COUNT(*) as cnt FROM {table} 
                GROUP BY {id_col} HAVING cnt > 1
            )
        """).fetchone()[0]
        status = "✓" if dupes == 0 else "✗"
        print(f"  {status} Duplicate {id_col} in {table}: {dupes}")
    
    # Negative values
    negatives = conn.execute("SELECT COUNT(*) FROM orders WHERE order_value < 0").fetchone()[0]
    print(f"  {'✓' if negatives == 0 else '✗'} Orders with negative value: {negatives}")
    
    neg_qty = conn.execute("SELECT COUNT(*) FROM order_item WHERE quantity < 1").fetchone()[0]
    print(f"  {'✓' if neg_qty == 0 else '✗'} Order items with invalid quantity: {neg_qty}")
    
    neg_price = conn.execute("SELECT COUNT(*) FROM order_item WHERE unit_price < 0").fetchone()[0]
    print(f"  {'✓' if neg_price == 0 else '✗'} Order items with negative unit_price: {neg_price}")
    
    neg_amount = conn.execute("SELECT COUNT(*) FROM payment WHERE amount < 0").fetchone()[0]
    print(f"  {'✓' if neg_amount == 0 else '✗'} Payments with negative amount: {neg_amount}")
    
    # NULL checks
    null_order_value = conn.execute("SELECT COUNT(*) FROM orders WHERE order_value IS NULL").fetchone()[0]
    print(f"  {'✓' if null_order_value == 0 else '✗'} Orders with NULL order_value: {null_order_value}")
    
    null_amount = conn.execute("SELECT COUNT(*) FROM payment WHERE amount IS NULL").fetchone()[0]
    print(f"  {'✓' if null_amount == 0 else '✗'} Payments with NULL amount: {null_amount}")
    
    null_customer = conn.execute("SELECT COUNT(*) FROM customer WHERE customer_id IS NULL").fetchone()[0]
    print(f"  {'✓' if null_customer == 0 else '✗'} Customers with NULL customer_id: {null_customer}")
    
    print()
    
    # 5. Business logic checks
    print("5. BUSINESS LOGIC CHECKS")
    print("-" * 50)
    
    # Order status distribution
    statuses = conn.execute("SELECT status, COUNT(*) as cnt FROM orders GROUP BY status").fetchall()
    print("  Order status distribution:")
    for s in statuses:
        print(f"    - {s['status']}: {s['cnt']} orders")
    
    # Payment method distribution
    methods = conn.execute("SELECT method, COUNT(*) as cnt FROM payment GROUP BY method").fetchall()
    print("  Payment method distribution:")
    for m in methods:
        print(f"    - {m['method']}: {m['cnt']} payments")
    
    # City distribution
    cities = conn.execute("""
        SELECT c.name, COUNT(o.order_id) as order_count
        FROM city c
        LEFT JOIN orders o ON o.city_id = c.id
        GROUP BY c.id
        ORDER BY order_count DESC
    """).fetchall()
    print("  Orders by city:")
    for c in cities:
        print(f"    - {c['name']}: {c['order_count']} orders")
    
    # Customer segment distribution
    segments = conn.execute("""
        SELECT segment, COUNT(*) as cnt 
        FROM customer 
        WHERE segment IS NOT NULL 
        GROUP BY segment
    """).fetchall()
    print("  Customer segment distribution:")
    for s in segments:
        print(f"    - {s['segment']}: {s['cnt']} customers")
    
    print()
    
    # 6. Discount and campaign analysis
    print("6. DISCOUNT & CAMPAIGN ANALYSIS")
    print("-" * 50)
    
    orders_with_discount = conn.execute("SELECT COUNT(*) FROM orders WHERE discount_id IS NOT NULL").fetchone()[0]
    print(f"  Orders with discount: {orders_with_discount}")
    
    unique_discounts = conn.execute("SELECT COUNT(DISTINCT discount_id) FROM orders WHERE discount_id IS NOT NULL").fetchone()[0]
    print(f"  Unique discount IDs used: {unique_discounts}")
    
    print()
    print("=" * 70)
    print("VALIDATION COMPLETE")
    print("=" * 70)
    
    return counts, validations


if __name__ == "__main__":
    counts, validations = validate_database()
