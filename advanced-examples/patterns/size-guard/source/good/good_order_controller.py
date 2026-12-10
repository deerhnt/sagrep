class OrderController:
    def __init__(self, create_order):
        self.create_order = create_order

    def create(self, request):
        return self.create_order.execute(request)


class CreateOrder:
    def execute(self, request):
        self.validate(request)
        return self.persist(request)

    def validate(self, request):
        return bool(request)

    def persist(self, request):
        return {"id": "order-1"}

