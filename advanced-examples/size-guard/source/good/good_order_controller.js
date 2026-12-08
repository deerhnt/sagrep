class OrderController {
  constructor(createOrder) {
    this.createOrder = createOrder;
  }

  create(request) {
    return this.createOrder.execute(request);
  }
}

class CreateOrder {
  execute(request) {
    this.validate(request);
    return this.persist(request);
  }
}

