// react.js - simple code-bloat / maintainability sample React code for Semgrep rule testing
import React, { useState } from 'react';

// [BLOAT 1] Debug console.log left in a component
function UserCard({ user }) {
  console.log("rendering UserCard", user);
  return <div>{user.name}</div>;
}

// [BLOAT 2] Commented-out JSX left in the tree
function Sidebar() {
  return (
    <aside>
      <nav>Home</nav>
      {/* <nav>Old Dashboard Link</nav> */}
      {/* <nav>Legacy Reports</nav> */}
    </aside>
  );
}

// [BLOAT 3] Component with too many props (should be grouped into an object)
function ProductCard(name, price, description, imageUrl, category, rating, stock) {
  return <div>{name}</div>;
}

// [BLOAT 4] Inline arrow function created fresh on every render
function LikeButton({ onLike }) {
  return <button onClick={() => onLike()}>Like</button>;
}

// [BLOAT 5] Redundant boolean comparison
function StatusBadge({ isActive }) {
  const active = isActive === true ? true : false;
  return <span>{active ? "Active" : "Inactive"}</span>;
}

export { UserCard, Sidebar, ProductCard, LikeButton, StatusBadge };
