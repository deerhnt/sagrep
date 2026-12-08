import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";

interface Product {
  id: string;
  name: string;
  price: number;
  thumbnailUrl: string;
  promoText: string;
}

function OrderScreen() {
  const [products, setProducts] = useState<Product[]>([]);

  useEffect(() => {
    const controller = new AbortController();
    fetch("/api/cart", { signal: controller.signal })
      .then((response) => response.json())
      .then((data: Product[]) => setProducts(data));
    return () => controller.abort();
  }, []);

  return (
    <main className="order-screen">
      <h1>Review order</h1>
      <ul className="order-list">
        {products.map((product) => (
          <li className="order-row" key={product.id}>
            <img src={product.thumbnailUrl} alt={product.name} className="order-thumb" />
            <span>{product.name}</span>
            <p className="order-promo">{product.promoText}</p>
            <strong>{product.price}</strong>
          </li>
        ))}
      </ul>
      <a
        href="https://example.com/shipping-policy"
        target="_blank"
        rel="noopener noreferrer"
      >
        Shipping policy
      </a>
      <button className="checkout-button" type="button">
        Place order
      </button>
    </main>
  );
}

const rootElement = document.getElementById("root");
if (rootElement) {
  createRoot(rootElement).render(<OrderScreen />);
}