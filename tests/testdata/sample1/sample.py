"""ID-910 module docstring"""
# ID-900 comment at file level
GLOBAL_TEXT = "ID-001"


class UserService:
    """ID-911 class docstring"""
    # ID-901 comment in class
    CLASS_TEXT = "none"

    def fetch(self, user_id):
        """ID-912 method docstring"""
        # ID-902 comment in method
        return "ID-101 # ID-102"  # ID-903 trailing comment

    def delete(self, user_id):
        return "none"


class OrderService:
    def fetch(self, order_id):
        return "ID-201"


def helper():
    return "ID-301"
