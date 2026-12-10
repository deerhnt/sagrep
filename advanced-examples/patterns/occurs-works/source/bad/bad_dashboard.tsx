import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const primaryClient = new QueryClient();
const secondaryClient = new QueryClient();

function DashboardPage({ userId }: { userId: string }) {
  const [title, setTitle] = useState("");
  const [items, setItems] = useState<string[]>([]);
  const [filter, setFilter] = useState("");
  const [visibleCount, setVisibleCount] = useState(0);

  useEffect(() => {
    document.title = title;
  }, [title]);

  useEffect(() => {
    // @ts-ignore legacy window bridge
    const cached = (window as any).__INITIAL_ITEMS__ as any;
    setItems(cached ?? []);
  }, [userId]);

  useEffect(() => {
    setVisibleCount(items.filter((item) => item.includes(filter)).length);
  }, [items, filter]);

  useEffect(() => {
    // @ts-ignore analytics global
    (window as any).trackDashboard?.(visibleCount);
  }, [visibleCount]);

  return (
    <main>
      <h1>{title}</h1>
      <input value={filter} onChange={(e) => setFilter(e.target.value)} />
      <p>{visibleCount} items</p>
    </main>
  );
}

createRoot(document.getElementById("root")!).render(
  <QueryClientProvider client={primaryClient}>
    <DashboardPage userId="u-1" />
  </QueryClientProvider>
);

createRoot(document.getElementById("modal-root")!).render(
  <QueryClientProvider client={secondaryClient}>
    <DashboardPage userId="u-2" />
  </QueryClientProvider>
);
