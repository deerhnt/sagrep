class FatOrderController:
    def create(self, request):
        customer = request["customer"]
        items = request["items"]
        address = request["address"]
        self.validate_customer(customer)
        self.validate_items(items)
        self.validate_address(address)
        self.reserve_inventory(items)
        amount = self.calculate_total(items)
        tax = self.calculate_tax(amount, address)
        payment = self.charge(customer, amount + tax)
        order = self.persist(customer, items, payment)
        self.publish_created(order)
        self.send_confirmation(customer, order)
        return order

    def validate_customer(self, customer):
        return bool(customer)

    def validate_items(self, items):
        return bool(items)

    def validate_address(self, address):
        return bool(address)

    def reserve_inventory(self, items):
        return True

    def calculate_total(self, items):
        return sum(item["price"] for item in items)

    def calculate_tax(self, amount, address):
        return amount * 0.1

    def charge(self, customer, amount):
        return amount

    def persist(self, customer, items, payment):
        return {"id": "order-1"}

    def publish_created(self, order):
        return None

    def send_confirmation(self, customer, order):
        return None

