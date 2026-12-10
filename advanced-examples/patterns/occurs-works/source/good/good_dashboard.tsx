import React, { useEffect, useMemo, useState } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const queryClient = new QueryClient();

interface DashboardProps {
  title: string;
  items: string[];
}

function DashboardPage({ title, items }: DashboardProps) {
  const [filter, setFilter] = useState("");

  useEffect(() => {
    document.title = title;
  }, [title]);

  const visibleCount = useMemo(
    () => items.filter((item) => item.includes(filter)).length,
    [items, filter]
  );

  // @ts-ignore temporary migration shim for legacy analytics global
  const analyticsReady = Boolean(window.analyticsVersion);

  return (
    <main data-analytics={analyticsReady}>
      <h1>{title}</h1>
      <input value={filter} onChange={(e) => setFilter(e.target.value)} />
      <p>{visibleCount} items</p>
    </main>
  );
}

createRoot(document.getElementById("root")!).render(
  <QueryClientProvider client={queryClient}>
    <DashboardPage title="Orders" items={["book", "pen"]} />
  </QueryClientProvider>
);
