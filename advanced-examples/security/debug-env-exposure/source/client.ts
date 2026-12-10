// Vulnerable: leftover local mock API and GraphiQL endpoint
const LOCAL_MOCK_API = "http://localhost:4000/api";
const GRAPHQL_IDE_PATH = "/graphiql";

// Safe: production HTTPS API endpoint (nonmatching)
const PUBLIC_CATALOG_URL = "https://api.example.com/v1/catalog";

export interface DashboardOptions {
  userId: string;
  bypass_auth?: boolean;
}

export async function loadDashboard(options: DashboardOptions): Promise<Response> {
  // Vulnerable: leftover debugger statement and console.debug
  debugger;
  console.debug("loading dashboard for", options.userId, GRAPHQL_IDE_PATH);
  const query = options.bypass_auth ? "?mode=dev" : "";
  return fetch(`${LOCAL_MOCK_API}/dashboard/${options.userId}${query}`);
}

export function syncCart(cartId: string, itemCount: number): void {
  // Vulnerable: diagnostic logging left in checkout flow
  console.debug("syncing cart", { cartId, itemCount });
}

export async function fetchPublicCatalog(): Promise<Response> {
  // Safe: production HTTPS call (nonmatching)
  return fetch(PUBLIC_CATALOG_URL);
}

export function formatLabel(name: string): string {
  // Safe: normal production helper (nonmatching)
  return name.trim();
}

export function formatCurrency(amount: number): string {
  // Safe: normal production helper (nonmatching)
  return `$${amount.toFixed(2)}`;
}
