import React, { useEffect, useState } from "react";
import ReactDOM from "react-dom";

interface Product {
  id: string;
  name: string;
  price: number;
  thumbnailUrl: string;
  promoHtml: string;
}

function OrderScreen() {
  const [products, setProducts] = useState<Product[]>([]);

  useEffect(async () => {
    const response = await fetch("/api/cart");
    const data = (await response.json()) as Product[];
    setProducts(data);
  }, []);

  return (
    <main className="order-screen">
      <h1>Review order</h1>
      <ul className="order-list">
        {products.map((product, index) => (
          <li className="order-row" key={index}>
            <img src={product.thumbnailUrl} className="order-thumb" />
            <span>{product.name}</span>
            <div dangerouslySetInnerHTML={{ __html: product.promoHtml }} />
            <strong>{product.price}</strong>
          </li>
        ))}
      </ul>
      <a href="https://example.com/shipping-policy" target="_blank">
        Shipping policy
      </a>
      <button className="checkout-button" type="button">
        Place order
      </button>
    </main>
  );
}

ReactDOM.render(<OrderScreen />, document.getElementById("root"));