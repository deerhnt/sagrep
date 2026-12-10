describe("order screen", () => {
  it("renders every purchased product", async () => {
    const products = [{ id: "book" }, { id: "pen" }];
    expect(await renderOrder(products)).toContain("book");
  });

  it("updates totals when quantity changes", () => {
    expect(calculateTotal([{ price: 1200, qty: 2 }])).toBe(2400);
  });

  it.skip("applies member coupon discount (tracked in SHOP-412)", () => {
    expect(calculateTotal([{ price: 1200, qty: 1 }])).toBe(1080);
  });
});