from sqlalchemy import func

from models import Order


def customer_order_filter():
    """Exclude the internal QA phone from customer-facing admin totals and lists."""
    phone = func.coalesce(Order.phone, "")
    for separator in (" ", "-", "(", ")"):
        phone = func.replace(phone, separator, "")
    return ~phone.in_(("9999999999", "+919999999999", "919999999999", "09999999999"))
