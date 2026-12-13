export function timeAgo(iso: string | null | undefined): string {
  if (!iso) return "-";
  const t = new Date(iso.endsWith("Z") || iso.includes("+") ? iso : `${iso}Z`).getTime();
  const s = Math.round((Date.now() - t) / 1000);
  if (s < 45) return "just now";
  const m = Math.round(s / 60);
  if (m < 60) return `${m} min ago`;
  const h = Math.round(m / 60);
  if (h < 24) return `${h} h ago`;
  const d = Math.round(h / 24);
  if (d < 30) return `${d} d ago`;
  return formatDate(iso);
}

export function formatDate(iso: string | null | undefined, withTime = false): string {
  if (!iso) return "-";
  const d = new Date(iso.endsWith("Z") || iso.includes("+") ? iso : `${iso}Z`);
  return d.toLocaleString(undefined, {
    year: "numeric", month: "short", day: "numeric",
    ...(withTime ? { hour: "2-digit", minute: "2-digit" } : {}),
  });
}

export function bytes(n: number): string {
  if (n < 1024) return `${n} B`;
  if (n < 1024 ** 2) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / 1024 ** 2).toFixed(1)} MB`;
}

export function num(v: unknown, digits = 3): string {
  if (v === null || v === undefined || v === "") return "-";
  const n = Number(v);
  if (Number.isNaN(n)) return String(v);
  if (Math.abs(n) >= 1000) return n.toLocaleString(undefined, { maximumFractionDigits: 1 });
  return Number.isInteger(n) ? String(n) : n.toFixed(digits);
}

export function pct(v: unknown): string {
  if (v === null || v === undefined) return "-";
  return `${(Number(v) * 100).toFixed(1)}%`;
}

export function compact(n: number): string {
  return Intl.NumberFormat(undefined, { notation: "compact", maximumFractionDigits: 1 }).format(n);
}

export const ALGO_LABELS: Record<string, string> = {
  logistic_regression: "Logistic Regression", random_forest: "Random Forest", gradient_boosting: "Gradient Boosting",
  svm: "Support Vector Machine", knn: "k-Nearest Neighbours", naive_bayes: "Naive Bayes",
  linear_regression: "Linear Regression", ridge: "Ridge Regression", svr: "Support Vector Regression",
  kmeans: "K-Means", isolation_forest: "Isolation Forest", local_outlier_factor: "Local Outlier Factor",
  ridge_seasonal: "Trend + Seasonality",
};
