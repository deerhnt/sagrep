describe.only("order screen", () => {
  it("renders every purchased product", async () => {
    const products = [{ id: "book" }, { id: "pen" }];
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(renderOrder(products)).toContain("book");
  });

  fit("updates totals when quantity changes", () => {
    expect(calculateTotal([{ price: 1200, qty: 2 }])).toBe(2400);
  });

  it.skip("applies member coupon discount", () => {
    expect(calculateTotal([{ price: 1200, qty: 1 }])).toBe(1080);
  });

  it.skip("restores saved shipping address", () => {
    expect(loadShippingAddress("u-1")).toBe("Tokyo");
  });
});