"""sample.py - simple code-bloat / maintainability sample for Semgrep rule testing"""

# [BLOAT 1] Debug print() left in production code
def load_user(user_id):
    print("load_user called with", user_id)
    return find_user_by_id(user_id)


# [BLOAT 2] Large block of dead, commented-out code
def calculate_total(items):
    # total = 0
    # for item in items:
    #     total += item["price"]
    # return total
    return sum(item["price"] for item in items)


# [BLOAT 3] Function with too many parameters
def create_order(order_id, customer_name, customer_email, item_id, item_name, quantity, price, discount):
    return {
        "id": order_id,
        "customer_name": customer_name,
        "customer_email": customer_email,
        "item_id": item_id,
        "item_name": item_name,
        "quantity": quantity,
        "price": price,
        "discount": discount,
    }


# [BLOAT 4] Deeply nested conditionals
def check_access(user):
    if user:
        if user.get("is_active"):
            if user.get("role") == "admin":
                return True
    return False


# [BLOAT 5] Redundant boolean comparison
def is_enabled(flag):
    if flag == True:
        return True
    return False
