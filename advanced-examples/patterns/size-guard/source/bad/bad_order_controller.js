class FatOrderController {
  create(request) {
    const customer = request.customer;
    const items = request.items;
    const address = request.address;
    this.validateCustomer(customer);
    this.validateItems(items);
    this.validateAddress(address);
    this.reserveInventory(items);
    const amount = this.calculateTotal(items);
    const tax = this.calculateTax(amount, address);
    const payment = this.charge(customer, amount + tax);
    const order = this.persist(customer, items, payment);
    this.publishCreated(order);
    this.sendConfirmation(customer, order);
    return order;
  }

  validateCustomer(customer) { return Boolean(customer); }
  validateItems(items) { return items.length > 0; }
  validateAddress(address) { return Boolean(address); }
  reserveInventory(items) { return true; }
  calculateTotal(items) { return items.reduce((sum, item) => sum + item.price, 0); }
  calculateTax(amount, address) { return amount * 0.1; }
  charge(customer, amount) { return amount; }
  persist(customer, items, payment) { return { id: "order-1" }; }
  publishCreated(order) {}
  sendConfirmation(customer, order) {}
}

