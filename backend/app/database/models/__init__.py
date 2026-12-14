"""
Model registry for the sqlite3-based data layer.

Each key is a table name; the value describes the columns (name, type, nullable,
primary key) used by the seed module and any future query builders.
"""

from app.database.models.customer import Customer
from app.database.models.product import Product
from app.database.models.order import Order
from app.database.models.order_item import OrderItem
from app.database.models.payment import Payment
from app.database.models.discount import Discount, DiscountUsage
from app.database.models.delivery import Delivery
from app.database.models.expense import Expense
from app.database.models.competitor import Competitor
from app.database.models.marketing_campaign import MarketingCampaign, CampaignUsage
from app.database.models.city import City

# Keep the SQLModel classes available for type hints/docs.
CustomerModel = Customer
ProductModel = Product
OrderModel = Order
OrderItemModel = OrderItem
PaymentModel = Payment
DiscountModel = Discount
DiscountUsageModel = DiscountUsage
DeliveryModel = Delivery
ExpenseModel = Expense
CompetitorModel = Competitor
CityModel = City

# Registry consumed by the database layer and seed module.
model_classes = {
    "city": City,
    "customer": Customer,
    "product": Product,
    "orders": Order,
    "order_item": OrderItem,
    "payment": Payment,
    "discount": Discount,
    "discount_usage": DiscountUsage,
    "delivery": Delivery,
    "expense": Expense,
    "competitor": Competitor,
    "marketing_campaign": MarketingCampaign,
    "campaign_usage": CampaignUsage,
}
