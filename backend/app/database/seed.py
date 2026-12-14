from datetime import date, datetime, timedelta
from random import Random
from typing import Any, Dict, List

# ---------------------------------------------------------------------------
# Seed helpers (private)
# ---------------------------------------------------------------------------

_rng = Random(20240607)


def _pick(options, rng=None):
    if not options:
        raise ValueError("cannot _pick from an empty list")
    use = rng if rng is not None else _rng
    return use.choice(options)


def _rand_date(start: date, end: date, rng: Random) -> date:
    delta = (end - start).days
    if delta <= 0:
        return start
    return start + timedelta(days=rng.randint(0, delta))


def _today() -> date:
    return date.today()


# ---------------------------------------------------------------------------
# City reference data (static demo dataset, labelled DEMO DATA)
# ---------------------------------------------------------------------------

CITIES: List[Dict[str, Any]] = [
    {
        "city_id": "CITY-001",
        "name": "Hyderabad",
        "state": "Telangana",
        "population_estimate": 6900000,
        "existing_quickbite_customers": 145,
        "existing_quickbite_orders": 860,
        "average_order_value": 198.0,
        "order_growth_rate": 11.8,
        "estimated_delivery_cost_per_order": 48.0,
        "estimated_profitability": 24.1,
        "has_quickbite_center": False,
        "notes": "Good profitability, low delivery cost, strong growth potential.",
        "created_at": "2024-01-01",
    },
    {
        "city_id": "CITY-002",
        "name": "Bengaluru",
        "state": "Karnataka",
        "population_estimate": 8450000,
        "existing_quickbite_customers": 190,
        "existing_quickbite_orders": 1120,
        "average_order_value": 205.0,
        "order_growth_rate": 14.3,
        "estimated_delivery_cost_per_order": 52.0,
        "estimated_profitability": 22.6,
        "has_quickbite_center": False,
        "notes": "High growth, good delivery economics, relatively lower competition.",
        "created_at": "2024-01-01",
    },
    {
        "city_id": "CITY-003",
        "name": "Mumbai",
        "state": "Maharashtra",
        "population_estimate": 12690000,
        "existing_quickbite_customers": 310,
        "existing_quickbite_orders": 1980,
        "average_order_value": 248.0,
        "order_growth_rate": 12.1,
        "estimated_delivery_cost_per_order": 70.0,
        "estimated_profitability": 15.4,
        "has_quickbite_center": False,
        "notes": "High AOV and growth, but high delivery cost and strong competition.",
        "created_at": "2024-01-01",
    },
    {
        "city_id": "CITY-004",
        "name": "Pune",
        "state": "Maharashtra",
        "population_estimate": 3120000,
        "existing_quickbite_customers": 420,
        "existing_quickbite_orders": 2840,
        "average_order_value": 215.0,
        "order_growth_rate": 8.4,
        "estimated_delivery_cost_per_order": 55.0,
        "estimated_profitability": 18.2,
        "has_quickbite_center": True,
        "notes": "Strong existing demand, moderate growth, well-established base.",
        "created_at": "2024-01-01",
    },
    {
        "city_id": "CITY-005",
        "name": "Chennai",
        "state": "Tamil Nadu",
        "population_estimate": 7100000,
        "existing_quickbite_customers": 110,
        "existing_quickbite_orders": 620,
        "average_order_value": 172.0,
        "order_growth_rate": 7.2,
        "estimated_delivery_cost_per_order": 44.0,
        "estimated_profitability": 21.6,
        "has_quickbite_center": False,
        "notes": "Stable market, moderate growth, reasonable delivery economics.",
        "created_at": "2024-01-01",
    },
    {
        "city_id": "CITY-006",
        "name": "Delhi",
        "state": "Delhi",
        "population_estimate": 16800000,
        "existing_quickbite_customers": 280,
        "existing_quickbite_orders": 1740,
        "average_order_value": 232.0,
        "order_growth_rate": 10.6,
        "estimated_delivery_cost_per_order": 65.0,
        "estimated_profitability": 14.8,
        "has_quickbite_center": False,
        "notes": "Large market, high competition, delivery cost elevated in peak traffic.",
        "created_at": "2024-01-01",
    },
    {
        "city_id": "CITY-007",
        "name": "Kolkata",
        "state": "West Bengal",
        "population_estimate": 10500000,
        "existing_quickbite_customers": 120,
        "existing_quickbite_orders": 680,
        "average_order_value": 168.0,
        "order_growth_rate": 6.4,
        "estimated_delivery_cost_per_order": 45.0,
        "estimated_profitability": 20.2,
        "has_quickbite_center": False,
        "notes": "Large market, slower growth, price-sensitive demand.",
        "created_at": "2024-01-01",
    },
    {
        "city_id": "CITY-008",
        "name": "Jaipur",
        "state": "Rajasthan",
        "population_estimate": 3000000,
        "existing_quickbite_customers": 78,
        "existing_quickbite_orders": 430,
        "average_order_value": 175.0,
        "order_growth_rate": 7.8,
        "estimated_delivery_cost_per_order": 40.0,
        "estimated_profitability": 28.4,
        "has_quickbite_center": False,
        "notes": "Very high margin, low delivery cost, but modest market size and growth.",
        "created_at": "2024-01-01",
    },
    {
        "city_id": "CITY-009",
        "name": "Ahmedabad",
        "state": "Gujarat",
        "population_estimate": 5600000,
        "existing_quickbite_customers": 95,
        "existing_quickbite_orders": 540,
        "average_order_value": 185.0,
        "order_growth_rate": 9.2,
        "estimated_delivery_cost_per_order": 42.0,
        "estimated_profitability": 26.8,
        "has_quickbite_center": False,
        "notes": "Low delivery cost, high margin, but smaller existing demand base.",
        "created_at": "2024-01-01",
    },
    {
        "city_id": "CITY-010",
        "name": "Lucknow",
        "state": "Uttar Pradesh",
        "population_estimate": 2900000,
        "existing_quickbite_customers": 52,
        "existing_quickbite_orders": 280,
        "average_order_value": 158.0,
        "order_growth_rate": 8.9,
        "estimated_delivery_cost_per_order": 38.0,
        "estimated_profitability": 25.6,
        "has_quickbite_center": False,
        "notes": "Small but growing market, low delivery cost, high margin opportunity.",
        "created_at": "2024-01-01",
    },
]

# ---------------------------------------------------------------------------
# Product reference data (static demo dataset, labelled DEMO DATA)
# ---------------------------------------------------------------------------

PRODUCTS: List[Dict[str, Any]] = [
    {"product_id": "PROD-001", "name": "Cheese Burger", "category": "Burgers", "subcategory": "Beef", "price": 220.0, "cost": 95.0, "created_at": "2024-01-01"},
    {"product_id": "PROD-002", "name": "Double Patty Burger", "category": "Burgers", "subcategory": "Beef", "price": 280.0, "cost": 118.0, "created_at": "2024-01-01"},
    {"product_id": "PROD-003", "name": "Chicken Burger", "category": "Burgers", "subcategory": "Chicken", "price": 195.0, "cost": 82.0, "created_at": "2024-01-01"},
    {"product_id": "PROD-004", "name": "Veggie Burger", "category": "Burgers", "subcategory": "Vegetarian", "price": 165.0, "cost": 68.0, "created_at": "2024-01-01"},
    {"product_id": "PROD-005", "name": "Mega Beef Burger", "category": "Burgers", "subcategory": "Beef", "price": 340.0, "cost": 142.0, "created_at": "2024-02-01"},
    {"product_id": "PROD-006", "name": "Spicy Chicken Burger", "category": "Burgers", "subcategory": "Chicken", "price": 210.0, "cost": 88.0, "created_at": "2024-02-01"},
    {"product_id": "PROD-007", "name": "Margherita Pizza", "category": "Pizzas", "subcategory": "Vegetarian", "price": 240.0, "cost": 98.0, "created_at": "2024-01-01"},
    {"product_id": "PROD-008", "name": "Pepperoni Pizza", "category": "Pizzas", "subcategory": "Non-Veg", "price": 340.0, "cost": 130.0, "created_at": "2024-01-01"},
    {"product_id": "PROD-009", "name": "Paneer Tikka Pizza", "category": "Pizzas", "subcategory": "Vegetarian", "price": 290.0, "cost": 118.0, "created_at": "2024-01-01"},
    {"product_id": "PROD-010", "name": "Cheese Burst Pizza", "category": "Pizzas", "subcategory": "Non-Veg", "price": 380.0, "cost": 150.0, "created_at": "2024-02-01"},
    {"product_id": "PROD-011", "name": "Farmhouse Pizza", "category": "Pizzas", "subcategory": "Vegetarian", "price": 320.0, "cost": 132.0, "created_at": "2024-02-01"},
    {"product_id": "PROD-012", "name": "Chicken Tikka Wrap", "category": "Rolls & Wraps", "subcategory": "Chicken", "price": 160.0, "cost": 65.0, "created_at": "2024-01-01"},
    {"product_id": "PROD-013", "name": "Paneer Wrap", "category": "Rolls & Wraps", "subcategory": "Vegetarian", "price": 145.0, "cost": 58.0, "created_at": "2024-01-01"},
    {"product_id": "PROD-014", "name": "Lamb Chops Roll", "category": "Rolls & Wraps", "subcategory": "Mutton", "price": 220.0, "cost": 102.0, "created_at": "2024-02-01"},
    {"product_id": "PROD-015", "name": "Chicken Biryani", "category": "Biryani & Rice", "subcategory": "Chicken", "price": 260.0, "cost": 108.0, "created_at": "2024-01-01"},
    {"product_id": "PROD-016", "name": "Paneer Biryani", "category": "Biryani & Rice", "subcategory": "Vegetarian", "price": 235.0, "cost": 98.0, "created_at": "2024-01-01"},
    {"product_id": "PROD-017", "name": "Mutton Biryani", "category": "Biryani & Rice", "subcategory": "Mutton", "price": 340.0, "cost": 158.0, "created_at": "2024-01-01"},
    {"product_id": "PROD-018", "name": "Veg Fried Rice", "category": "Biryani & Rice", "subcategory": "Vegetarian", "price": 180.0, "cost": 72.0, "created_at": "2024-02-01"},
    {"product_id": "PROD-019", "name": "Chicken Fried Rice", "category": "Biryani & Rice", "subcategory": "Chicken", "price": 210.0, "cost": 88.0, "created_at": "2024-02-01"},
    {"product_id": "PROD-020", "name": "Cheese Pasta", "category": "Pasta", "subcategory": "Vegetarian", "price": 200.0, "cost": 82.0, "created_at": "2024-01-01"},
    {"product_id": "PROD-021", "name": "Tomato Pasta", "category": "Pasta", "subcategory": "Vegetarian", "price": 180.0, "cost": 74.0, "created_at": "2024-01-01"},
    {"product_id": "PROD-022", "name": "Creamy Chicken Pasta", "category": "Pasta", "subcategory": "Chicken", "price": 240.0, "cost": 102.0, "created_at": "2024-02-01"},
    {"product_id": "PROD-023", "name": "Grilled Cheese Sandwich", "category": "Sandwiches", "subcategory": "Vegetarian", "price": 120.0, "cost": 48.0, "created_at": "2024-01-01"},
    {"product_id": "PROD-024", "name": "Chicken Club Sandwich", "category": "Sandwiches", "subcategory": "Chicken", "price": 155.0, "cost": 64.0, "created_at": "2024-01-01"},
    {"product_id": "PROD-025", "name": "Veg Sandwich", "category": "Sandwiches", "subcategory": "Vegetarian", "price": 95.0, "cost": 38.0, "created_at": "2024-01-01"},
    {"product_id": "PROD-026", "name": "Paneer Butter Masala", "category": "North Indian", "subcategory": "Vegetarian", "price": 220.0, "cost": 92.0, "created_at": "2024-01-01"},
    {"product_id": "PROD-027", "name": "Dal Makhani", "category": "North Indian", "subcategory": "Vegetarian", "price": 180.0, "cost": 72.0, "created_at": "2024-01-01"},
    {"product_id": "PROD-028", "name": "Butter Chicken", "category": "North Indian", "subcategory": "Chicken", "price": 260.0, "cost": 112.0, "created_at": "2024-01-01"},
    {"product_id": "PROD-029", "name": "Chicken Tikka Masala", "category": "North Indian", "subcategory": "Chicken", "price": 240.0, "cost": 104.0, "created_at": "2024-02-01"},
    {"product_id": "PROD-030", "name": "Palak Paneer", "category": "North Indian", "subcategory": "Vegetarian", "price": 200.0, "cost": 84.0, "created_at": "2024-02-01"},
    {"product_id": "PROD-031", "name": "Masala Dosa", "category": "South Indian", "subcategory": "Vegetarian", "price": 140.0, "cost": 56.0, "created_at": "2024-01-01"},
    {"product_id": "PROD-032", "name": "Idli Sambar", "category": "South Indian", "subcategory": "Vegetarian", "price": 95.0, "cost": 38.0, "created_at": "2024-01-01"},
    {"product_id": "PROD-033", "name": "Medu Vada", "category": "South Indian", "subcategory": "Vegetarian", "price": 85.0, "cost": 34.0, "created_at": "2024-01-01"},
    {"product_id": "PROD-034", "name": "Hyderabadi Chicken Biryani", "category": "South Indian", "subcategory": "Chicken", "price": 220.0, "cost": 95.0, "created_at": "2024-01-01"},
    {"product_id": "PROD-035", "name": "Chicken Manchurian", "category": "Chinese", "subcategory": "Chicken", "price": 200.0, "cost": 84.0, "created_at": "2024-01-01"},
    {"product_id": "PROD-036", "name": "Veg Manchurian", "category": "Chinese", "subcategory": "Vegetarian", "price": 160.0, "cost": 66.0, "created_at": "2024-01-01"},
    {"product_id": "PROD-037", "name": "Gobi Manchurian", "category": "Chinese", "subcategory": "Vegetarian", "price": 155.0, "cost": 62.0, "created_at": "2024-01-01"},
    {"product_id": "PROD-038", "name": "Noodles", "category": "Chinese", "subcategory": "Vegetarian", "price": 170.0, "cost": 68.0, "created_at": "2024-02-01"},
    {"product_id": "PROD-039", "name": "Chicken Noodles", "category": "Chinese", "subcategory": "Chicken", "price": 200.0, "cost": 84.0, "created_at": "2024-02-01"},
    {"product_id": "PROD-040", "name": "Spring Roll", "category": "Chinese", "subcategory": "Vegetarian", "price": 120.0, "cost": 48.0, "created_at": "2024-02-01"},
    {"product_id": "PROD-041", "name": "Cake Slice", "category": "Desserts", "subcategory": "Baked", "price": 90.0, "cost": 38.0, "created_at": "2024-01-01"},
    {"product_id": "PROD-042", "name": "Ice Cream Cup", "category": "Desserts", "subcategory": "Frozen", "price": 75.0, "cost": 30.0, "created_at": "2024-01-01"},
    {"product_id": "PROD-043", "name": "Brownie", "category": "Desserts", "subcategory": "Baked", "price": 100.0, "cost": 42.0, "created_at": "2024-02-01"},
    {"product_id": "PROD-044", "name": "Fruit Lassi", "category": "Desserts", "subcategory": "Drinks", "price": 85.0, "cost": 32.0, "created_at": "2024-02-01"},
    {"product_id": "PROD-045", "name": "Mushroom Soup", "category": "Desserts", "subcategory": "Soup", "price": 110.0, "cost": 45.0, "created_at": "2024-02-01"},
    {"product_id": "PROD-046", "name": "Cola", "category": "Beverages", "subcategory": "Soft Drink", "price": 45.0, "cost": 18.0, "created_at": "2024-01-01"},
    {"product_id": "PROD-047", "name": "Sprite", "category": "Beverages", "subcategory": "Soft Drink", "price": 45.0, "cost": 18.0, "created_at": "2024-01-01"},
    {"product_id": "PROD-048", "name": "Fresh Lime Soda", "category": "Beverages", "subcategory": "Fresh", "price": 55.0, "cost": 22.0, "created_at": "2024-02-01"},
    {"product_id": "PROD-049", "name": "Mango Shake", "category": "Beverages", "subcategory": "Fresh", "price": 95.0, "cost": 38.0, "created_at": "2024-02-01"},
    {"product_id": "PROD-050", "name": "Badam Milk", "category": "Beverages", "subcategory": "Fresh", "price": 85.0, "cost": 34.0, "created_at": "2024-02-01"},
    {"product_id": "PROD-051", "name": "Green Tea", "category": "Beverages", "subcategory": "Tea", "price": 60.0, "cost": 24.0, "created_at": "2024-02-01"},
    {"product_id": "PROD-052", "name": "Lemon Tea", "category": "Beverages", "subcategory": "Tea", "price": 55.0, "cost": 22.0, "created_at": "2024-02-01"},
]

# ---------------------------------------------------------------------------
# Customer reference data
# ---------------------------------------------------------------------------

FIRST_NAMES = [
    "Aarav", "Aanya", "Advik", "Anaya", "Arjun", "Ayla", "Ayan", "Diya",
    "Ishaan", "Ivaan", "Kiara", "Kian", "Kaira", "Mohammed", "Zara",
    "Rohan", "Riya", "Saanvi", "Vihaan", "Ananya", "Vivaan", "Myra",
    "Atharv", "Prisha", "Shaurya", "Sara", "Reyansh", "Anika", "Aadhya",
    "Reyanshi", "Jhanvi", "Aaradhya", "Sara", "Zain", "Zoya", "Kabir",
    "Zara", "Hania", "Fatima", "Ahmed", "Sana", "Omar", "Layla", "Yusuf",
    "Aarush", "Varsha", "Nitya", "Praveen", "Lakshmi", "Srinivas", "Anand",
    "Ramesh", "Suresh", "Meena", "Kamala", "Raghav", "Partik", "Ishita",
]
LAST_NAMES: List[str] = [
    "Smith", "Johnson", "Williams", "Brown", "Jones", "Garcia", "Miller", "Davis",
    "Rodriguez", "Martinez", "Hernandez", "Lopez", "Gonzalez", "Wilson", "Anderson",
    "Thomas", "Taylor", "Moore", "Jackson", "Martin", "Lee", "Perez", "Thompson",
    "White", "Harris", "Sanchez", "Clark", "Ramirez", "Lewis", "Robinson",
    "Walker", "Young", "Allen", "King", "Wright", "Scott", "Torres", "Nguyen",
    "Hill", "Flores", "Green", "Adams", "Nelson", "Baker", "Hall", "Rivera",
    "Campbell", "Mitchell", "Carter", "Roberts", "Patel", "Singh", "Kumar",
    "Sharma", "Verma", "Joshi", "Agarwal", "Mehta", "Banerjee", "Chakraborty",
    "Das", "Mukherjee", "Pandey", "Yadav", "Khatri", "Verma", "Gupta", "Malhotra",
    "Jain", "Saraf", "Reddy", "Nair", "Menon", "Iyer", "Banerji", "Chatterjee",
    "Sinha", "Ganguly", "Roy", "Biswas", "Sarkar", "Mondal", "Bhatt", "Shah",
    "Nair", "Kurup", "Menon", "Pillai", "Rao", "Reddy", "Varma", "Prasad",
]

EMAIL_DOMAINS = ["gmail.com", "yahoo.com", "outlook.com", "hotmail.com", "icloud.com"]

CUSTOMER_SEGMENTS = ["Champions", "Loyal Customers", "Potential Loyalists", "New Customers", "At Risk", "Lost Customers"]
CHURN_RISK = ["low", "medium", "high"]

ORDER_STATUSES = ["completed", "completed", "completed", "completed", "pending", "cancelled"]
PAYMENT_METHODS = ["UPI", "Credit Card", "Debit Card", "Wallet", "Cash on Delivery"]
DISPATCH_HOURS = [11, 12, 13, 18, 19, 20, 21, 22]

DISCOUNT_CAMPAIGNS: List[Dict[str, Any]] = [
    {"discount_id": "DISC-001", "campaign_name": "Weekend Burger Offer", "discount_type": "percent", "value": 20.0, "start_date": "2024-03-01 00:00:00", "end_date": "2024-05-31 23:59:59", "is_active": True},
    {"discount_id": "DISC-002", "campaign_name": "Free Drink with Pizza", "discount_type": "free_item", "value": 0.0, "start_date": "2024-03-15 00:00:00", "end_date": "2024-06-15 23:59:59", "is_active": True},
    {"discount_id": "DISC-003", "campaign_name": "New Customer 50 Off", "discount_type": "fixed", "value": 50.0, "start_date": "2024-01-01 00:00:00", "end_date": "2024-06-30 23:59:59", "is_active": True},
    {"discount_id": "DISC-004", "campaign_name": "Weekend Family Bundle", "discount_type": "fixed", "value": 120.0, "start_date": "2024-02-01 00:00:00", "end_date": "2024-05-15 23:59:59", "is_active": False},
    {"discount_id": "DISC-005", "campaign_name": "Midweek 15 Percent Off", "discount_type": "percent", "value": 15.0, "start_date": "2024-01-15 00:00:00", "end_date": "2024-06-30 23:59:59", "is_active": True},
    {"discount_id": "DISC-006", "campaign_name": "Super Tuesday", "discount_type": "percent", "value": 10.0, "start_date": "2024-04-01 00:00:00", "end_date": "2024-06-30 23:59:59", "is_active": True},
    {"discount_id": "DISC-007", "campaign_name": "App First Order", "discount_type": "fixed", "value": 75.0, "start_date": "2024-01-01 00:00:00", "end_date": "2024-06-30 23:59:59", "is_active": True},
    {"discount_id": "DISC-008", "campaign_name": "Rainy Day Flat 30 Off", "discount_type": "fixed", "value": 30.0, "start_date": "2024-03-01 00:00:00", "end_date": "2024-06-30 23:59:59", "is_active": True},
]

EXPENSE_CATEGORIES = [
    "Delivery Partner Fees",
    "Staff Salaries",
    "Rent & Utilities",
    "Marketing & Promotions",
    "Technology & Platforms",
    "Packaging",
    "Vehicle Maintenance",
    "Admin & Overheads",
]

PRODUCT_CATEGORIES: List[str] = [
    "Burgers", "Pizzas", "Rolls & Wraps", "Biryani & Rice", "Pasta",
    "Sandwiches", "North Indian", "South Indian", "Chinese", "Desserts",
    "Beverages",
]

TABLE_PRODUCTS: List[Dict[str, Any]] = [
    {"product_id": "PROD-EXTRA-001", "name": "Paneer Tikka Roll", "category": "Rolls & Wraps", "subcategory": "Vegetarian", "price": 150.0, "cost": 62.0, "created_at": "2024-02-15"},
    {"product_id": "PROD-EXTRA-002", "name": "Keema Naan", "category": "Biryani & Rice", "subcategory": "Mutton", "price": 180.0, "cost": 78.0, "created_at": "2024-03-01"},
    {"product_id": "PROD-EXTRA-003", "name": "Spring Veg Rolls", "category": "Rolls & Wraps", "subcategory": "Vegetarian", "price": 110.0, "cost": 46.0, "created_at": "2024-03-10"},
    {"product_id": "PROD-EXTRA-004", "name": "Chicken Seekh Kebab", "category": "North Indian", "subcategory": "Chicken", "price": 210.0, "cost": 95.0, "created_at": "2024-03-20"},
    {"product_id": "PROD-EXTRA-005", "name": "Pav Bhaji", "category": "South Indian", "subcategory": "Vegetarian", "price": 130.0, "cost": 55.0, "created_at": "2024-04-01"},
    {"product_id": "PROD-EXTRA-006", "name": "Gulab Jamun", "category": "Desserts", "subcategory": "Baked", "price": 70.0, "cost": 28.0, "created_at": "2024-04-10"},
    {"product_id": "PROD-EXTRA-007", "name": "Chocolate Shake", "category": "Beverages", "subcategory": "Fresh", "price": 80.0, "cost": 32.0, "created_at": "2024-04-20"},
    {"product_id": "PROD-EXTRA-008", "name": "Aloo Paratha", "category": "North Indian", "subcategory": "Vegetarian", "price": 140.0, "cost": 58.0, "created_at": "2024-05-01"},
]

# ---------------------------------------------------------------------------
# Customers
# ---------------------------------------------------------------------------


def freq_to_monetary(freq: int, avg_order_value: float) -> float:
    return freq * avg_order_value * (0.9 + _rng.random() * 0.2)


def generate_customers(conn) -> List[Dict[str, Any]]:
    customers: list[dict[str, Any]] = []
    used_ids: set[str] = set()
    city_ids = conn.execute("SELECT id, city_id, average_order_value FROM city").fetchall()

    i = 1
    while len(customers) < 500 and i < 10000:
        cid = f"CUST-{i:04d}"
        if cid in used_ids:
            i += 1
            continue
        used_ids.add(cid)

        city_row = _pick(city_ids, _rng)
        # Handle both sqlite3.Row and tuple formats
        if isinstance(city_row, tuple):
            city_id = city_row[0]
            avg_aov = city_row[2] if len(city_row) > 2 else None
        else:
            city_id = city_row["id"]
            avg_aov = city_row["average_order_value"]
        if not avg_aov:
            avg_aov = 200.0
        signup = _rand_date(date(2023, 1, 1), _today(), _rng)

        if signup >= date(2024, 4, 1):
            segment = _pick(["New Customers", "Potential Loyalists"], _rng)
        elif signup >= date(2023, 9, 1):
            segment = _pick(["Potential Loyalists", "Loyal Customers", "Champions"], _rng)
        else:
            segment = _pick(["Champions", "Loyal Customers", "At Risk", "Lost Customers"], _rng)

        recency_days = (_today() - signup).days
        frequency = _rng.randint(1, 40)
        if segment == "Champions":
            frequency = _rng.randint(20, 40)
        elif segment == "Loyal Customers":
            frequency = _rng.randint(12, 25)
        elif segment == "Potential Loyalists":
            frequency = _rng.randint(5, 12)
        elif segment == "New Customers":
            frequency = _rng.randint(1, 4)
        elif segment == "At Risk":
            frequency = _rng.randint(6, 15)
            recency_days = max(recency_days, _rng.randint(30, 90))
        else:
            frequency = _rng.randint(1, 5)
            recency_days = max(recency_days, _rng.randint(60, 180))

        monetary_base = freq_to_monetary(frequency, avg_aov)
        rfm_monetary = monetary_base * (0.8 + _rng.random() * 0.4)

        churn = _pick(["low", "medium", "high"], _rng)
        if segment in ["Champions", "Loyal Customers"]:
            churn = _pick(["low", "medium"], _rng)
        elif segment == "At Risk":
            churn = _pick(["medium", "high"], _rng)
        elif segment == "Lost Customers":
            churn = _pick(["high"], _rng)

        lifetime_value = rfm_monetary * (1 + frequency * 0.12)

        customers.append({
            "customer_id": cid,
            "name": f"{_pick(FIRST_NAMES, _rng)} {_pick(LAST_NAMES, _rng)}",
            "email": f"{cid.lower()}@{_pick(EMAIL_DOMAINS, _rng)}",
            "city_id": city_id,
            "signup_date": signup.isoformat(),
            "segment": segment,
            "rfm_recency": recency_days,
            "rfm_frequency": frequency,
            "rfm_monetary": round(rfm_monetary, 2),
            "lifetime_value": round(lifetime_value, 2),
            "churn_risk": churn,
            "is_active": segment not in ["Lost Customers"],
            "created_at": "2024-01-01",
        })
        i += 1

    return customers


# ---------------------------------------------------------------------------
# Orders
# ---------------------------------------------------------------------------


def generate_orders(conn, customers: List[Dict[str, Any]], products: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    orders: list[dict[str, Any]] = []
    order_items: list[dict[str, Any]] = []
    payments: list[dict[str, Any]] = []
    deliveries: list[dict[str, Any]] = []
    discounts: list[dict[str, Any]] = []
    discount_usages: list[dict[str, Any]] = []

    product_lookup = {p["product_id"]: p for p in products}
    cust_lookup = {c["customer_id"]: c for c in customers}

    exp = 1
    for i in range(2000):
        order_id = f"ORD-{i + 1:06d}"

        day_offset = _rng.randint(0, 365)
        order_date = _today() - timedelta(days=day_offset)
        hour = _pick(DISPATCH_HOURS, _rng)
        minute = _rng.randint(0, 59)
        dt = datetime(order_date.year, order_date.month, order_date.day, hour, minute)
        order_date_str = dt.isoformat()

        cust = _pick(customers, _rng)
        city_id = cust["city_id"]

        use_discount = _rng.random() < 0.42
        discount_applied = 0.0
        discount_id = None
        order_value_before = 0.0
        order_value_after = 0.0

        if use_discount:
            campaign = _pick(DISCOUNT_CAMPAIGNS, _rng)
            discount_id = campaign["discount_id"]
            discounts.append(campaign)
            num_items = _rng.randint(1, 3)
            selected = [_pick(products, _rng) for _ in range(num_items)]
            before_total = sum(p["price"] * _rng.randint(1, 3) for p in selected)
            if campaign["discount_type"] == "percent":
                discount_applied = round(before_total * campaign["value"] / 100, 2)
            elif campaign["discount_type"] == "fixed":
                discount_applied = min(campaign["value"], before_total * 0.35)
            else:
                discount_applied = round(before_total * 0.08, 2)
            order_value_before = before_total
            order_value_after = round(before_total - discount_applied, 2)
        else:
            num_items = _rng.randint(1, 3)
            selected = [_pick(products, _rng) for _ in range(num_items)]
            order_value_before = sum(p["price"] * _rng.randint(1, 3) for p in selected)
            order_value_after = round(order_value_before, 2)

        order_value = order_value_after
        status = _pick(ORDER_STATUSES, _rng)
        is_return = status == "cancelled" and _rng.random() < 0.2

        orders.append({
            "order_id": order_id,
            "customer_id": cust["customer_id"],
            "city_id": city_id,
            "discount_id": discount_id,
            "order_date": order_date_str,
            "order_value": order_value,
            "status": status,
            "is_return": int(is_return),
            "created_at": datetime.utcnow().isoformat(),
        })

        for p in selected:
            qty = _rng.randint(1, 3)
            p_obj = product_lookup[p["product_id"]]
            line_value = round(p_obj["price"] * qty, 2)
            line_cost = round(p_obj["cost"] * qty, 2)
            order_items.append({
                "order_id": order_id,
                "product_id": p["product_id"],
                "quantity": qty,
                "unit_price": p_obj["price"],
                "unit_cost": p_obj["cost"],
                "line_value": line_value,
                "line_cost": line_cost,
                "created_at": datetime.utcnow().isoformat(),
            })

        if status == "completed":
            payments.append({
                "payment_id": f"PAY-{exp:06d}",
                "order_id": order_id,
                "amount": order_value,
                "method": _pick(PAYMENT_METHODS, _rng),
                "status": "completed",
                "created_at": datetime.utcnow().isoformat(),
            })

            delivery_fee = round(_rng.randint(25, 60), 2)
            delivery_cost = round(delivery_fee * (1.1 + _rng.random() * 0.4), 2)
            delivery_time = _rng.randint(12, 55)
            deliveries.append({
                "delivery_id": f"DEL-{exp:06d}",
                "order_id": order_id,
                "delivery_fee": delivery_fee,
                "delivery_cost": delivery_cost,
                "delivery_time_minutes": delivery_time,
                "delivery_status": "delivered",
                "created_at": datetime.utcnow().isoformat(),
            })

            if discount_id:
                discount_usages.append({
                    "order_id": order_id,
                    "discount_id": discount_id,
                    "discount_applied": discount_applied,
                    "order_value_before": order_value_before,
                    "order_value_after": order_value_after,
                    "created_at": datetime.utcnow().isoformat(),
                })

        exp += 1

    return orders, order_items, payments, deliveries, discounts, discount_usages


# ---------------------------------------------------------------------------
# Expenses
# ---------------------------------------------------------------------------


def generate_expenses(conn) -> List[Dict[str, Any]]:
    expenses: list[dict[str, Any]] = []
    for month in range(1, 13):
        for cat in EXPENSE_CATEGORIES:
            base = {
                "Delivery Partner Fees": 38000,
                "Staff Salaries": 52000,
                "Rent & Utilities": 18000,
                "Marketing & Promotions": 14000 + (month * 1200),
                "Technology & Platforms": 9000,
                "Packaging": 7000 + (month * 400),
                "Vehicle Maintenance": 5000,
                "Admin & Overheads": 6000,
            }[cat]
            amount = round(base * (0.9 + _rng.random() * 0.2), 2)
            expenses.append({
                "expense_id": f"EXP-{len(expenses) + 1:03d}",
                "category": cat,
                "amount": amount,
                "expense_date": date(2024, month, 28).isoformat(),
                "description": f"{cat} — {date(2024, month, 1).strftime('%B %Y')}",
                "is_fixed": cat in ["Staff Salaries", "Rent & Utilities", "Admin & Overheads", "Technology & Platforms"],
                "created_at": "2024-01-01",
            })
    return expenses


# ---------------------------------------------------------------------------
# Competitors (DEMO estimates)
# ---------------------------------------------------------------------------


def generate_competitors(conn) -> List[Dict[str, Any]]:
    competitors: list[dict[str, Any]] = []
    city_rows = conn.execute("SELECT id, city_id FROM city").fetchall()
    if not city_rows:
        return competitors
    names = ["FoodRun", "QuickEats", "BiteNow", "Delhivery Foods", "Swiggy", "Zomato", "UberEats", "LocalBites", "TasteTown", "GharKaOrder"]
    for city_row in city_rows:
        num_comps = _rng.randint(1, 3)
        for _ in range(num_comps):
            name = _pick(names, _rng)
            share = round(_rng.randint(15, 45) + _rng.random() * 10, 1)
            comp_id = f"COMP-{len(competitors) + 1:03d}"
            competitors.append({
                "competitor_id": comp_id,
                "city_id": city_row["id"],
                "name": name,
                "estimated_market_share": min(share, 60.0),
                "estimated_customers": _rng.randint(50, 500),
                "estimated_revenue": round(_rng.randint(50000, 500000), 2),
                "delivery_fee": round(_rng.choice([29, 39, 49, 0]), 2),
                "estimated_rating": round(4.0 + _rng.random() * 0.9, 1),
                "estimated_delivery_time": _rng.randint(20, 45),
                "source": "DEMO ESTIMATE",
                "created_at": "2024-01-01",
            })
    return competitors


# ---------------------------------------------------------------------------
# Seed orchestration
# ---------------------------------------------------------------------------


def seed_everything(conn) -> None:
    cursor = conn.cursor()

    cities = CITIES
    cursor.executemany("""
        INSERT INTO city (city_id, name, state, population_estimate,
                          existing_quickbite_customers, existing_quickbite_orders,
                          average_order_value, order_growth_rate,
                          estimated_delivery_cost_per_order, estimated_profitability,
                          has_quickbite_center, notes, created_at)
        VALUES (:city_id, :name, :state, :population_estimate,
                :existing_quickbite_customers, :existing_quickbite_orders,
                :average_order_value, :order_growth_rate,
                :estimated_delivery_cost_per_order, :estimated_profitability,
                :has_quickbite_center, :notes, :created_at)
    """, cities)

    products = PRODUCTS + TABLE_PRODUCTS + [
        {"product_id": "PROD-EXTRA-009", "name": "Aloo Tikki", "category": "Biryani & Rice", "subcategory": "Vegetarian", "price": 90.0, "cost": 38.0, "created_at": "2024-05-15"},
        {"product_id": "PROD-EXTRA-010", "name": "Chana Masala", "category": "North Indian", "subcategory": "Vegetarian", "price": 160.0, "cost": 68.0, "created_at": "2024-05-20"},
    ]
    cursor.executemany("""
        INSERT INTO product (product_id, name, category, subcategory, price, cost, is_active, created_at)
        VALUES (:product_id, :name, :category, :subcategory, :price, :cost, 1, :created_at)
    """, products)

    customers = generate_customers(conn)
    cursor.executemany("""
        INSERT INTO customer (customer_id, name, email, city_id, signup_date,
                              segment, rfm_recency, rfm_frequency, rfm_monetary,
                              lifetime_value, churn_risk, is_active, created_at)
        VALUES (:customer_id, :name, :email, :city_id, :signup_date,
                :segment, :rfm_recency, :rfm_frequency, :rfm_monetary,
                :lifetime_value, :churn_risk, :is_active, :created_at)
    """, customers)

    orders, order_items, payments, deliveries, discounts, discount_usages = generate_orders(conn, customers, products)
    cursor.executemany("""
        INSERT INTO orders (order_id, customer_id, city_id, discount_id, order_date, order_value, status, is_return, created_at)
        VALUES (:order_id, :customer_id, :city_id, :discount_id, :order_date, :order_value, :status, :is_return, :created_at)
    """, [
        {
            "order_id": o["order_id"],
            "customer_id": o["customer_id"],
            "city_id": int(o["city_id"]),
            "discount_id": o.get("discount_id"),
            "order_date": str(o["order_date"]).split(" ")[0] if o.get("order_date") else None,
            "order_value": float(o["order_value"]),
            "status": o["status"],
            "is_return": int(bool(o.get("is_return", False))),
            "created_at": str(o.get("created_at", "2024-01-01")).split(" ")[0] if o.get("created_at") else "2024-01-01",
        }
        for o in orders
    ])
    cursor.executemany("""
        INSERT INTO order_item (order_id, product_id, quantity, unit_price, unit_cost, line_value, line_cost, created_at)
        VALUES (:order_id, :product_id, :quantity, :unit_price, :unit_cost, :line_value, :line_cost, :created_at)
    """, order_items)
    cursor.executemany("""
        INSERT INTO payment (payment_id, order_id, amount, method, status, created_at)
        VALUES (:payment_id, :order_id, :amount, :method, :status, :created_at)
    """, payments)
    cursor.executemany("""
        INSERT INTO delivery (delivery_id, order_id, delivery_fee, delivery_cost, delivery_time_minutes, delivery_status, created_at)
        VALUES (:delivery_id, :order_id, :delivery_fee, :delivery_cost, :delivery_time_minutes, :delivery_status, :created_at)
    """, deliveries)
    # De-duplicate discount rows (generate_orders may emit the same discount_id many times)
    seen = set()
    unique_discounts: list[dict[str, Any]] = []
    for d in discounts:
        did = d.get("discount_id")
        if not did or did in seen:
            continue
        seen.add(did)

        def _date_text(raw):
            if raw is None:
                return None
            s = str(raw).strip()
            if not s:
                return None
            # accept ISO text possibly with a time component
            return s.split(" ")[0].split("T")[0]

        unique_discounts.append({
            "discount_id": did,
            "campaign_name": d.get("campaign_name", ""),
            "discount_type": d.get("discount_type", "percent"),
            "value": float(d.get("value", 0.0)),
            "start_date": _date_text(d.get("start_date")),
            "end_date": _date_text(d.get("end_date")),
            "usage_limit": 0,
            "used_count": 0,
            "total_discount_given": 0.0,
            "total_revenue_with_discount": 0.0,
            "is_active": bool(d.get("is_active", True)),
            "created_at": "2024-01-01",
        })
    cursor.executemany("""
        INSERT INTO discount (discount_id, campaign_name, discount_type, value, start_date, end_date, usage_limit, used_count, total_discount_given, total_revenue_with_discount, is_active, created_at)
        VALUES (:discount_id, :campaign_name, :discount_type, :value, :start_date, :end_date, :usage_limit, :used_count, :total_discount_given, :total_revenue_with_discount, :is_active, :created_at)
    """, unique_discounts)
    cursor.executemany("""
        INSERT INTO discount_usage (order_id, discount_id, discount_applied, order_value_before, order_value_after, created_at)
        VALUES (:order_id, :discount_id, :discount_applied, :order_value_before, :order_value_after, :created_at)
    """, discount_usages)

    expenses = generate_expenses(conn)
    cursor.executemany("""
        INSERT INTO expense (expense_id, category, amount, expense_date, description, is_fixed, created_at)
        VALUES (:expense_id, :category, :amount, :expense_date, :description, :is_fixed, :created_at)
    """, [
        {
            "expense_id": e.get("expense_id"),
            "category": e.get("category"),
            "amount": float(e.get("amount", 0.0)),
            "expense_date": (str(e.get("expense_date") or "").split(" ")[0].split("T")[0]),
            "description": e.get("description"),
            "is_fixed": int(bool(e.get("is_fixed", False))),
            "created_at": "2024-01-01",
        }
        for e in expenses
    ])

    competitors = generate_competitors(conn)
    cursor.executemany("""
        INSERT INTO competitor (competitor_id, city_id, name, estimated_market_share,
                                estimated_customers, estimated_revenue, delivery_fee,
                                estimated_rating, estimated_delivery_time, source, created_at)
        VALUES (:competitor_id, :city_id, :name, :estimated_market_share,
                :estimated_customers, :estimated_revenue, :delivery_fee,
                :estimated_rating, :estimated_delivery_time, :source, :created_at)
    """, [
        {
            "competitor_id": c.get("competitor_id"),
            "city_id": int(c.get("city_id", 0)),
            "name": c.get("name", ""),
            "estimated_market_share": float(c.get("estimated_market_share", 0.0)),
            "estimated_customers": int(c.get("estimated_customers", 0)),
            "estimated_revenue": float(c.get("estimated_revenue", 0.0)),
            "delivery_fee": float(c.get("delivery_fee")) if c.get("delivery_fee") is not None else None,
            "estimated_rating": float(c.get("estimated_rating")) if c.get("estimated_rating") is not None else None,
            "estimated_delivery_time": int(c.get("estimated_delivery_time")) if c.get("estimated_delivery_time") is not None else None,
            "source": c.get("source", "DEMO ESTIMATE"),
            "created_at": "2024-01-01",
        }
        for c in competitors
    ])

    # Marketing campaigns (static DEMO dataset)
    campaigns = [
        {"campaign_id": "MC-001", "name": "Super Tuesday App Push", "channel": "Push Notification", "city_id": None, "start_date": "2024-04-02", "end_date": "2024-06-25", "budget_inr": 45000.0, "spend_inr": 42000.0, "impressions": 120000, "clicks": 9800, "conversions": 1450, "acquired_customers": 620, "total_revenue_attributed": 410000.0, "total_discount_cost": 98000.0, "is_active": True, "created_at": "2024-01-01"},
        {"campaign_id": "MC-002", "name": "Weekend Bundle Email Blast", "channel": "Email", "city_id": None, "start_date": "2024-03-01", "end_date": "2024-06-30", "budget_inr": 30000.0, "spend_inr": 28500.0, "impressions": 85000, "clicks": 7200, "conversions": 980, "acquired_customers": 340, "total_revenue_attributed": 210000.0, "total_discount_cost": 52000.0, "is_active": True, "created_at": "2024-01-01"},
        {"campaign_id": "MC-003", "name": "Hyderabad On-Table Flyers", "channel": "Print", "city_id": 1, "start_date": "2024-02-15", "end_date": "2024-05-20", "budget_inr": 25000.0, "spend_inr": 24000.0, "impressions": 40000, "clicks": 0, "conversions": 420, "acquired_customers": 180, "total_revenue_attributed": 98000.0, "total_discount_cost": 24000.0, "is_active": False, "created_at": "2024-01-01"},
        {"campaign_id": "MC-004", "name": "Bengaluru College Campus Ambassadors", "channel": "Referral", "city_id": 2, "start_date": "2024-01-10", "end_date": "2024-04-30", "budget_inr": 50000.0, "spend_inr": 50000.0, "impressions": 30000, "clicks": 0, "conversions": 1100, "acquired_customers": 880, "total_revenue_attributed": 320000.0, "total_discount_cost": 120000.0, "is_active": False, "created_at": "2024-01-01"},
        {"campaign_id": "MC-005", "name": "Mumbai Diwali Offer", "channel": "Social", "city_id": 3, "start_date": "2024-11-01", "end_date": "2024-11-30", "budget_inr": 75000.0, "spend_inr": 72000.0, "impressions": 210000, "clicks": 15400, "conversions": 2600, "acquired_customers": 1100, "total_revenue_attributed": 780000.0, "total_discount_cost": 240000.0, "is_active": False, "created_at": "2024-01-01"},
        {"campaign_id": "MC-006", "name": "Pune Repeat Customer Loyalty SMS", "channel": "SMS", "city_id": 4, "start_date": "2024-03-15", "end_date": "2024-06-15", "budget_inr": 18000.0, "spend_inr": 17500.0, "impressions": 45000, "clicks": 0, "conversions": 2200, "acquired_customers": 120, "total_revenue_attributed": 260000.0, "total_discount_cost": 45000.0, "is_active": True, "created_at": "2024-01-01"},
        {"campaign_id": "MC-007", "name": "Chennai Festival Combo Ads", "channel": "Digital Display", "city_id": 5, "start_date": "2024-05-01", "end_date": "2024-05-31", "budget_inr": 32000.0, "spend_inr": 31000.0, "impressions": 95000, "clicks": 6200, "conversions": 780, "acquired_customers": 320, "total_revenue_attributed": 170000.0, "total_discount_cost": 42000.0, "is_active": False, "created_at": "2024-01-01"},
        {"campaign_id": "MC-008", "name": "Delhi Lunch Rush Push", "channel": "Push Notification", "city_id": 6, "start_date": "2024-04-01", "end_date": "2024-06-30", "budget_inr": 28000.0, "spend_inr": 27000.0, "impressions": 78000, "clicks": 5400, "conversions": 920, "acquired_customers": 410, "total_revenue_attributed": 190000.0, "total_discount_cost": 38000.0, "is_active": True, "created_at": "2024-01-01"},
        {"campaign_id": "MC-009", "name": "Kolkata New Listing Opening Offer", "channel": "Email", "city_id": 7, "start_date": "2024-02-01", "end_date": "2024-03-15", "budget_inr": 20000.0, "spend_inr": 19500.0, "impressions": 38000, "clicks": 2800, "conversions": 340, "acquired_customers": 150, "total_revenue_attributed": 72000.0, "total_discount_cost": 18000.0, "is_active": False, "created_at": "2024-01-01"},
        {"campaign_id": "MC-010", "name": "Jaipur Summer Family Combo", "channel": "Social", "city_id": 8, "start_date": "2024-05-01", "end_date": "2024-06-15", "budget_inr": 22000.0, "spend_inr": 21000.0, "impressions": 52000, "clicks": 3600, "conversions": 520, "acquired_customers": 240, "total_revenue_attributed": 120000.0, "total_discount_cost": 28000.0, "is_active": True, "created_at": "2024-01-01"},
        {"campaign_id": "MC-011", "name": "Ahmedabad Enterprise Bulk Lunch", "channel": "Direct Sales", "city_id": 9, "start_date": "2024-03-01", "end_date": "2024-06-30", "budget_inr": 38000.0, "spend_inr": 36000.0, "impressions": 0, "clicks": 0, "conversions": 640, "acquired_customers": 220, "total_revenue_attributed": 180000.0, "total_discount_cost": 54000.0, "is_active": True, "created_at": "2024-01-01"},
        {"campaign_id": "MC-012", "name": "Lucknow Festival Weekend Ads", "channel": "Digital Display", "city_id": 10, "start_date": "2024-04-15", "end_date": "2024-05-15", "budget_inr": 18000.0, "spend_inr": 17000.0, "impressions": 46000, "clicks": 3100, "conversions": 380, "acquired_customers": 180, "total_revenue_attributed": 92000.0, "total_discount_cost": 22000.0, "is_active": False, "created_at": "2024-01-01"},
        {"campaign_id": "MC-013", "name": "Pan-India Free Drink Launch", "channel": "Email", "city_id": None, "start_date": "2024-03-15", "end_date": "2024-06-30", "budget_inr": 60000.0, "spend_inr": 58000.0, "impressions": 150000, "clicks": 12400, "conversions": 2100, "acquired_customers": 980, "total_revenue_attributed": 480000.0, "total_discount_cost": 160000.0, "is_active": True, "created_at": "2024-01-01"},
        {"campaign_id": "MC-014", "name": "Repeat Customer Birthday Coupon", "channel": "Push Notification", "city_id": None, "start_date": "2024-01-01", "end_date": "2024-12-31", "budget_inr": 25000.0, "spend_inr": 24500.0, "impressions": 64000, "clicks": 4800, "conversions": 2600, "acquired_customers": 260, "total_revenue_attributed": 620000.0, "total_discount_cost": 85000.0, "is_active": True, "created_at": "2024-01-01"},
        {"campaign_id": "MC-015", "name": "New City Launch Free Delivery", "channel": "Social", "city_id": None, "start_date": "2024-02-01", "end_date": "2024-04-30", "budget_inr": 55000.0, "spend_inr": 53000.0, "impressions": 110000, "clicks": 8200, "conversions": 1800, "acquired_customers": 760, "total_revenue_attributed": 340000.0, "total_discount_cost": 92000.0, "is_active": False, "created_at": "2024-01-01"},
        {"campaign_id": "MC-016", "name": "Office Lunch Bulk Discount", "channel": "Direct Sales", "city_id": 3, "start_date": "2024-05-01", "end_date": "2024-06-30", "budget_inr": 40000.0, "spend_inr": 39000.0, "impressions": 0, "clicks": 0, "conversions": 780, "acquired_customers": 310, "total_revenue_attributed": 210000.0, "total_discount_cost": 62000.0, "is_active": True, "created_at": "2024-01-01"},
        {"campaign_id": "MC-017", "name": "College Festival Tie-Up", "channel": "Referral", "city_id": 2, "start_date": "2024-03-01", "end_date": "2024-03-31", "budget_inr": 35000.0, "spend_inr": 34000.0, "impressions": 0, "clicks": 0, "conversions": 1600, "acquired_customers": 1100, "total_revenue_attributed": 240000.0, "total_discount_cost": 70000.0, "is_active": False, "created_at": "2024-01-01"},
        {"campaign_id": "MC-018", "name": "Weekend No Minimum Order", "channel": "Push Notification", "city_id": None, "start_date": "2024-04-01", "end_date": "2024-06-30", "budget_inr": 42000.0, "spend_inr": 40000.0, "impressions": 92000, "clicks": 6800, "conversions": 1500, "acquired_customers": 600, "total_revenue_attributed": 310000.0, "total_discount_cost": 78000.0, "is_active": True, "created_at": "2024-01-01"},
        {"campaign_id": "MC-019", "name": "First-Time User App Welcome", "channel": "Push Notification", "city_id": None, "start_date": "2024-01-01", "end_date": "2024-12-31", "budget_inr": 30000.0, "spend_inr": 29000.0, "impressions": 130000, "clicks": 11200, "conversions": 3200, "acquired_customers": 1400, "total_revenue_attributed": 420000.0, "total_discount_cost": 110000.0, "is_active": True, "created_at": "2024-01-01"},
        {"campaign_id": "MC-020", "name": "Rainy Day Discount Blast", "channel": "Email", "city_id": None, "start_date": "2024-03-01", "end_date": "2024-06-30", "budget_inr": 22000.0, "spend_inr": 21000.0, "impressions": 70000, "clicks": 5200, "conversions": 900, "acquired_customers": 380, "total_revenue_attributed": 160000.0, "total_discount_cost": 34000.0, "is_active": True, "created_at": "2024-01-01"},
    ]
    cursor.executemany("""
        INSERT INTO marketing_campaign (campaign_id, name, channel, city_id, start_date, end_date,
                                        budget_inr, spend_inr, impressions, clicks, conversions,
                                        acquired_customers, total_revenue_attributed, total_discount_cost,
                                        is_active, created_at)
        VALUES (:campaign_id, :name, :channel, :city_id, :start_date, :end_date,
                :budget_inr, :spend_inr, :impressions, :clicks, :conversions,
                :acquired_customers, :total_revenue_attributed, :total_discount_cost,
                :is_active, :created_at)
    """, [
        {
            "campaign_id": c.get("campaign_id"),
            "name": c.get("name", ""),
            "channel": c.get("channel", ""),
            "city_id": c.get("city_id"),
            "start_date": str(c.get("start_date", "2024-01-01")).split(" ")[0].split("T")[0],
            "end_date": str(c.get("end_date" or "")).split(" ")[0].split("T")[0] if c.get("end_date") else None,
            "budget_inr": float(c.get("budget_inr", 0.0)),
            "spend_inr": float(c.get("spend_inr", 0.0)),
            "impressions": int(c.get("impressions", 0)),
            "clicks": int(c.get("clicks", 0)),
            "conversions": int(c.get("conversions", 0)),
            "acquired_customers": int(c.get("acquired_customers", 0)),
            "total_revenue_attributed": float(c.get("total_revenue_attributed", 0.0)),
            "total_discount_cost": float(c.get("total_discount_cost", 0.0)),
            "is_active": bool(c.get("is_active", True)),
            "created_at": "2024-01-01",
        }
        for c in campaigns
    ])

    # Campaign usage: link discount promotions to marketing campaigns and record conversions

    # Build discount_id -> campaign_id mapping
    name_to_campaign = {}
    for campaign in campaigns:
        cname = campaign["name"].lower().replace(" ", "").replace("-", "")
        name_to_campaign[cname] = campaign["campaign_id"]

    discount_to_campaign = {}
    for disc in DISCOUNT_CAMPAIGNS:
        did = disc["discount_id"]
        cname = disc["campaign_name"].lower().replace(" ", "").replace("-", "")
        cid = name_to_campaign.get(cname)
        if cid:
            discount_to_campaign[did] = cid
        else:
            for nc, cid2 in name_to_campaign.items():
                if cname in nc or nc in cname:
                    discount_to_campaign[did] = cid2
                    break

    cursor.execute("SELECT id, order_id, discount_id FROM orders WHERE discount_id IS NOT NULL")
    orders_with_discounts = cursor.fetchall()
    used_order_ids = set()
    for orow in orders_with_discounts:
        if orow["order_id"] in used_order_ids:
            continue
        did = orow["discount_id"]
        cid = discount_to_campaign.get(did)
        if not cid:
            continue
        cursor.execute("SELECT order_id, order_value FROM orders WHERE order_id = ?", (orow["order_id"],))
        order_row = cursor.fetchone()
        if not order_row:
            continue
        conversion_value = float(order_row["order_value"])
        cursor.execute("""
            INSERT INTO campaign_usage (order_id, campaign_id, conversion_value, created_at)
            VALUES (?, ?, ?, '2024-01-01')
        """, (orow["order_id"], cid, conversion_value))
        used_order_ids.add(orow["order_id"])

    # Update discount aggregates from usage
    cursor.execute("""
        UPDATE discount SET
            used_count = (SELECT COUNT(*) FROM discount_usage WHERE discount_id = discount.discount_id),
            total_discount_given = COALESCE((SELECT SUM(discount_applied) FROM discount_usage WHERE discount_id = discount.discount_id), 0),
            total_revenue_with_discount = COALESCE((SELECT SUM(order_value_after) FROM discount_usage WHERE discount_id = discount.discount_id), 0)
    """)


    # Update discount aggregates from usage
    cursor.execute("""
        UPDATE discount SET
            used_count = (SELECT COUNT(*) FROM discount_usage WHERE discount_id = discount.discount_id),
            total_discount_given = COALESCE((SELECT SUM(discount_applied) FROM discount_usage WHERE discount_id = discount.discount_id), 0),
            total_revenue_with_discount = COALESCE((SELECT SUM(order_value_after) FROM discount_usage WHERE discount_id = discount.discount_id), 0)
    """)

    # Update campaign aggregates from usage
    cursor.execute("""
        UPDATE marketing_campaign SET
            conversions = (SELECT COUNT(*) FROM campaign_usage WHERE campaign_id = marketing_campaign.campaign_id),
            total_revenue_attributed = COALESCE((SELECT SUM(conversion_value) FROM campaign_usage WHERE campaign_id = marketing_campaign.campaign_id), 0)
    """)

    conn.commit()
    print(f"Seed complete: {len(cities)} cities, {len(products)} products, "
          f"{len(customers)} customers, {len(orders)} orders, "
          f"{len(order_items)} order items, {len(payments)} payments, "
          f"{len(deliveries)} deliveries, {len(discounts)} discounts, "
          f"{len(discount_usages)} discount usages, {len(expenses)} expenses, "
          f"{len(competitors)} competitors, {len(campaigns)} campaigns.")
